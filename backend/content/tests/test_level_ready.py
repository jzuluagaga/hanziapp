"""Nivel listo para anunciarse (R-CON-16): comando check_level_ready."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from content.models import Character, ValidationResult, VersionStatus
from hanzi_backend.testing import HANZI, make_word

from .helpers import editor


class CheckLevelReady(TestCase):
    def setUp(self):
        self.editor = editor()

    def set_reviewer(self, *words):
        for word in words:
            for base in word.base_versions.filter(status=VersionStatus.PUBLISHED):
                base.published_by = self.editor
                base.save(update_fields=["published_by"])
            for language in word.language_versions.filter(status=VersionStatus.PUBLISHED):
                language.published_by = self.editor
                language.save(update_fields=["published_by"])

    def run_command(self) -> tuple[int, str]:
        stdout = StringIO()
        code = 0
        try:
            call_command("check_level_ready", level=1, language="es", stdout=stdout)
        except SystemExit as exc:
            code = exc.code
        return code, stdout.getvalue()

    def test_check_level_ready_reports_missing(self):
        complete = make_word(1, 1, "我", publish="es")
        unpublished = make_word(1, 2, "你", publish=None)
        no_audio = make_word(1, 3, "水", publish="es", audio=False)
        no_reviewer = make_word(1, 4, "茶", publish="es")
        failed = make_word(1, 5, "好", publish="es")
        unlinked = make_word(1, 6, "猫", publish="es", writing=False)  # fuera de la lista y sin load_characters
        self.set_reviewer(complete, no_audio, failed, unlinked)
        ValidationResult.objects.create(
            base_version=failed.base_versions.get(status=VersionStatus.PUBLISHED),
            code="word_in_example", passed=False,
        )
        Character.objects.filter(char="水").update(has_stroke_data=False)

        code, output = self.run_command()

        self.assertEqual(code, 1)
        self.assertIn("NO LISTO", output)
        self.assertIn(unpublished.hanzi, output)  # sin publicar
        self.assertIn("sin revisor", output)
        self.assertIn(no_reviewer.hanzi, output)
        self.assertIn("validación fallida", output)
        self.assertIn("Sin audio", output)
        self.assertIn(no_audio.hanzi, output)
        self.assertIn("Sin datos de trazos", output)
        self.assertIn("水", output)
        self.assertIn("猫 (sin enlazar", output)

    def test_check_level_ready_passes_complete_level(self):
        words = [make_word(1, i + 1, HANZI[i], publish="es") for i in range(3)]
        self.set_reviewer(*words)

        code, output = self.run_command()

        self.assertEqual(code, 0)
        self.assertIn("LISTO", output)
        self.assertNotIn("NO LISTO", output)
