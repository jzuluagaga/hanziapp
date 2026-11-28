"""
Vista de revisión palabra por palabra dentro del panel (HU-E13-03, D-12, D-13) y
filtro lateral «Validación fallida» de las listas de versiones.

Publicar solo pasa por `editorial.publish_word`: aquí se comprueba que la vista lo llama y
que el registro de auditoría y el evento salen de ese servicio, no de la vista.
"""
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from analytics.models import Event
from content.models import AudioAsset, ExampleTranslation, VersionStatus, Word, WordBaseVersion
from content.services.editorial import publish_word
from content.services.validation import validate_base, validate_language
from ops.models import AuditLog

from .helpers import GOOD_EXAMPLES, editor, make_base, make_language, setup_syllabus

BAD_EXAMPLES = ["我喝水。", "我吃饭。", "你喝吗？"]  # el segundo no lleva 喝: falla word_in_example


class ReviewViewBase(TestCase):
    def setUp(self):
        self.words = setup_syllabus()
        self.editor = editor()
        get_user_model().objects.filter(pk=self.editor.pk).update(is_staff=True)
        self.client.force_login(self.editor)
        self.url = reverse("admin:content_word_review")

    def draft(self, hanzi, examples=GOOD_EXAMPLES, word=None):
        base = make_base(word or self.words[hanzi], examples=examples)
        language = make_language(base)
        validate_base(base)
        validate_language(language)
        return base, language

    @staticmethod
    def shown(response):
        card = response.context["card"]
        return card["word"].hanzi if card else None

    @staticmethod
    def flashed(response):
        return [str(m) for m in response.context["messages"]]


class ReviewViewTests(ReviewViewBase):
    def test_review_view_requires_editor(self):
        base, _ = self.draft("喝")
        word = self.words["喝"]

        self.client.logout()
        anonymous = self.client.get(self.url)
        self.assertEqual(anonymous.status_code, 302)
        self.assertIn("/admin/login/", anonymous["Location"])

        staff = get_user_model().objects.create_user(email="staff@example.com", password="x", username="staff", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, {"word": word.pk}).status_code, 403)
        base.refresh_from_db()
        self.assertEqual(base.status, VersionStatus.DRAFT)
        self.assertFalse(AuditLog.objects.filter(action="content_published").exists())

        self.client.force_login(self.editor)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.shown(response), "喝")

    def test_review_view_shows_next_unpublished_in_syllabus_order(self):
        for hanzi in ["看", "水", "茶", "喝"]:  # creados en desorden; el orden del sílabo es 水, 茶, 喝, 看
            self.draft(hanzi)
        publish_word(self.words["喝"], "es", self.editor)  # lo publicado no entra a la cola

        response = self.client.get(self.url)
        self.assertEqual(self.shown(response), "水")
        self.assertContains(response, "Faltan 3 por revisar en HSK 1")
        card = response.context["card"]
        self.assertEqual([s["meaning"] for s in card["senses"]], ["beber"])
        self.assertEqual(len(card["senses"][0]["examples"]), 3)
        self.assertEqual(card["senses"][0]["examples"][0]["translation"], "Yo bebo agua.")

        order = [self.shown(self.client.get(self.url, {"after": self.words[h].pk})) for h in ["水", "茶", "看"]]
        self.assertEqual(order, ["茶", "看", None])  # 喝 ya está publicada; 我 no tiene contenido
        end = self.client.get(self.url, {"after": self.words["看"].pk})
        self.assertContains(end, "No quedan palabras por revisar")
        self.assertEqual(end.context["restart_url"], self.url)

    def test_review_publish_and_next_uses_editorial_service(self):
        for hanzi in ["水", "喝", "看"]:
            self.draft(hanzi)
        word = self.words["喝"]

        with mock.patch("content.admin.publish_word", wraps=publish_word) as service:
            response = self.client.post(self.url, {"word": word.pk}, follow=True)

        service.assert_called_once()
        args, _ = service.call_args
        self.assertEqual((args[0], args[1], args[2].pk), (word, "es", self.editor.pk))
        self.assertEqual(word.base_versions.get().status, VersionStatus.PUBLISHED)
        self.assertEqual(word.language_versions.get().status, VersionStatus.PUBLISHED)
        self.assertEqual(self.shown(response), "看")  # la siguiente después de 喝; 水 queda atrás del cursor
        self.assertIn("Publicada: 喝.", self.flashed(response))
        # La auditoría y el evento los deja el servicio, una vez por capa publicada.
        entries = AuditLog.objects.filter(action="content_published")
        self.assertEqual(entries.count(), 2)
        self.assertEqual({e.actor_id for e in entries}, {self.editor.pk})
        self.assertEqual({e.reason for e in entries}, {"Revisión palabra por palabra"})
        self.assertEqual(Event.objects.filter(name="content_published").count(), 2)

    def test_review_cannot_publish_with_failed_validation(self):
        base, _ = self.draft("喝", examples=BAD_EXAMPLES)
        page = self.client.get(self.url)
        self.assertIn("word_in_example", page.context["card"]["failed_codes"])
        self.assertFalse(page.context["can_publish"])
        self.assertContains(page, "Hay validaciones fallidas")

        # Aunque se fuerce el envío con el botón desactivado, decide publish_word.
        response = self.client.post(self.url, {"word": self.words["喝"].pk}, follow=True)
        base.refresh_from_db()
        self.assertEqual(base.status, VersionStatus.DRAFT)
        self.assertFalse(AuditLog.objects.filter(action="content_published").exists())
        self.assertFalse(Event.objects.filter(name="content_published").exists())
        self.assertTrue(any("word_in_example" in m for m in self.flashed(response)))
        self.assertEqual(self.shown(response), "喝")  # se queda en la misma palabra

    def test_review_revalidates_drafts_after_a_rejection(self):
        base, _ = self.draft("喝")
        AudioAsset.objects.all().delete()  # lo guardado dice ✓, pero ya no es cierto
        before = self.client.get(self.url)
        self.assertTrue(before.context["can_publish"])

        response = self.client.post(self.url, {"word": self.words["喝"].pk}, follow=True)
        self.assertTrue(base.validations.filter(code="audio_present", passed=False).exists())
        self.assertFalse(response.context["can_publish"])
        self.assertTrue(any("audio_present" in m for m in self.flashed(response)))

    def test_review_skip_moves_on_without_writing(self):
        for hanzi in ["水", "茶"]:
            self.draft(hanzi)
        first = self.client.get(self.url)
        self.assertEqual(self.shown(first), "水")
        entries = AuditLog.objects.count()

        skipped = self.client.get(first.context["skip_url"])
        self.assertEqual(self.shown(skipped), "茶")
        self.assertEqual(AuditLog.objects.count(), entries)
        self.assertEqual(WordBaseVersion.objects.filter(status=VersionStatus.DRAFT).count(), 2)
        # Lo saltado vuelve al reabrir la cola.
        self.assertEqual(self.shown(self.client.get(self.url)), "水")

    def test_review_filters_by_level_validation_and_code(self):
        self.draft("喝")  # limpia, HSK 1
        self.draft("看", examples=BAD_EXAMPLES)  # falla word_in_example, HSK 1
        level2 = Word.objects.create(hanzi="吃", pinyin="chī", hsk_level=2, syllabus_order=1)
        self.draft("吃", word=level2)  # sus ejemplos no llevan 吃, HSK 2

        def first(**params):
            return self.shown(self.client.get(self.url, params))

        self.assertEqual(first(level=2), "吃")
        self.assertEqual(first(validation="clean"), "喝")
        self.assertEqual(first(validation="failed"), "看")
        self.assertEqual(first(validation="failed", after=self.words["看"].pk), "吃")
        self.assertEqual(first(code="word_in_example"), "看")
        self.assertIsNone(first(code="audio_present"))
        self.assertEqual(first(code="no_existe"), "喝")  # un código desconocido se ignora

        clean = self.client.get(self.url, {"validation": "clean"})
        self.assertContains(clean, "Faltan 2 por revisar en HSK 1")  # el nivel entero, sin filtros de validación
        self.assertContains(clean, "1 con este filtro")
        # Volver desde «Editar» (word=) no depende de los filtros de validación.
        self.assertEqual(first(validation="clean", word=self.words["看"].pk), "看")

    def test_review_edit_link_returns_to_the_same_word(self):
        base, _ = self.draft("喝")
        for codename in ("view_wordbaseversion", "change_wordbaseversion"):
            self.editor.user_permissions.add(Permission.objects.get(codename=codename))
        page = self.client.get(self.url, {"level": 1})
        edit = page.context["edit_url"]
        self.assertTrue(edit.startswith(reverse("admin:content_wordbaseversion_change", args=[base.pk])))

        sense = base.senses.get()
        data = {
            "senses-TOTAL_FORMS": "1", "senses-INITIAL_FORMS": "1", "senses-MIN_NUM_FORMS": "0", "senses-MAX_NUM_FORMS": "1000",
            "senses-0-id": sense.pk, "senses-0-base_version": base.pk, "senses-0-position": sense.position,
            "senses-0-pos": sense.pos, "senses-0-reading": "", "senses-0-source_gloss": "",
            "validations-TOTAL_FORMS": "0", "validations-INITIAL_FORMS": "0",
            "validations-MIN_NUM_FORMS": "0", "validations-MAX_NUM_FORMS": "1000",
            "_save": "Guardar",
        }
        # «Guardar y continuar editando» conserva el regreso a la revisión.
        kept = self.client.post(edit, {**data, "_continue": "Guardar y continuar"})
        self.assertEqual(kept.status_code, 302)
        self.assertIn("_review=", kept["Location"])
        edit = kept["Location"]

        saved = self.client.post(edit, data)
        self.assertEqual(saved.status_code, 302, getattr(saved, "context", None) and saved.context.get("errors"))
        back = urlparse(saved["Location"])
        self.assertEqual(back.path, self.url)
        self.assertEqual(parse_qs(back.query), {"word": [str(self.words["喝"].pk)], "level": ["1"]})

        # Sin permiso para el formulario del borrador, el enlace no se ofrece.
        self.editor.user_permissions.remove(*Permission.objects.filter(codename__in=["view_wordbaseversion", "change_wordbaseversion"]))
        again = self.client.get(self.url)
        self.assertEqual(again.status_code, 200)
        self.assertIsNone(again.context["edit_url"])

    def test_review_ignores_non_ascii_digits_in_params(self):
        self.draft("喝")
        for params in ({"level": "²"}, {"word": "²"}, {"after": "³"}):
            response = self.client.get(self.url, params)
            self.assertEqual(response.status_code, 200, params)
        self.assertEqual(self.client.post(self.url, {"word": "²"}).status_code, 404)

    def test_review_blocks_base_whose_language_lacks_draft(self):
        # Base y «es» publicadas; luego una base nueva en borrador sin su «es»: publish_word la rechazaría (R-CON-05).
        self.draft("喝")
        publish_word(self.words["喝"], "es", self.editor)
        new_base = make_base(self.words["喝"])
        validate_base(new_base)
        page = self.client.get(self.url, {"word": self.words["喝"].pk})
        self.assertEqual(self.shown(page), "喝")
        self.assertTrue(page.context["card"]["language_on_other_base"])
        self.assertFalse(page.context["can_publish"])
        self.assertContains(page, "no tiene borrador sobre esta")


class FailedValidationFilterTests(TestCase):
    def setUp(self):
        self.words = setup_syllabus()
        self.good_base = make_base(self.words["喝"])
        self.good_language = make_language(self.good_base)
        self.bad_base = make_base(self.words["看"], examples=GOOD_EXAMPLES)  # sin 看: falla word_in_example
        self.bad_language = make_language(self.bad_base)
        ExampleTranslation.objects.filter(language_version=self.bad_language).first().delete()  # falla translation_complete
        for version in (self.good_base, self.bad_base):
            validate_base(version)
        for version in (self.good_language, self.bad_language):
            validate_language(version)
        admin = get_user_model().objects.create_superuser(email="admin@example.com", password="x", username="admin")
        self.client.force_login(admin)

    def listed(self, model, **params):
        response = self.client.get(reverse(f"admin:content_{model}_changelist"), params)
        self.assertEqual(response.status_code, 200)
        return response, {v.pk for v in response.context["cl"].result_list}

    def test_failed_validation_filter(self):
        _, everything = self.listed("wordbaseversion")
        self.assertEqual(everything, {self.good_base.pk, self.bad_base.pk})

        page, only_bad = self.listed("wordbaseversion", failed_validation="word_in_example")
        self.assertEqual(only_bad, {self.bad_base.pk})
        self.assertContains(page, "validación fallida")  # el filtro lateral
        self.assertContains(page, "Códigos fallidos")  # la columna
        self.assertContains(page, "word_in_example</td>")  # con el código fallido de la fila

        self.assertEqual(self.listed("wordbaseversion", failed_validation="any")[1], {self.bad_base.pk})
        self.assertEqual(self.listed("wordbaseversion", failed_validation="audio_present")[1], set())
        self.assertEqual(self.listed("wordbaseversion", failed_validation="translation_complete")[1], set())  # de la otra capa

        _, language_only_bad = self.listed("languagecontentversion", failed_validation="translation_complete")
        self.assertEqual(language_only_bad, {self.bad_language.pk})
        self.assertEqual(self.listed("languagecontentversion", failed_validation="any")[1], {self.bad_language.pk})
        self.assertEqual(self.listed("languagecontentversion", failed_validation="word_in_example")[1], set())
