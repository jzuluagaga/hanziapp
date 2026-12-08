"""
Paso 11 de 08-contenido.md §2 (R-CON-16): comprueba si un nivel está listo para
anunciarse como disponible. Solo lectura: no modifica nada.

Comprueba las condiciones automatizables de 08-contenido.md §5:
  1. palabras del sílabo publicadas en el idioma (100 %).
  2. versiones publicadas sin revisor o con validaciones fallidas (Q-23).
  3. palabras publicadas sin audio de la palabra o de alguno de sus ejemplos.
  4. caracteres del nivel (lista de escritura y palabras) sin datos de trazos.

Termina con "LISTO" (código 0) o "NO LISTO" (código 1).
"""
import sys
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from content.models import (
    Character, Example, LanguageContentVersion, VersionStatus, Word, WordBaseVersion,
)
from content.services.reading import audio_urls, level_characters, published_counts, syllabus_totals

SHOW = 20


def _published(language: str, level: int):
    return LanguageContentVersion.objects.filter(
        language_id=language,
        status=VersionStatus.PUBLISHED,
        base_version__status=VersionStatus.PUBLISHED,
        word__hsk_level=level,
        word__retired_at__isnull=True,
    )


class Command(BaseCommand):
    help = "Comprueba las condiciones automatizables de 08-contenido.md §5 (R-CON-16)."

    def add_arguments(self, parser):
        parser.add_argument("--level", type=int, required=True, help="Nivel HSK (1 a 6).")
        parser.add_argument("--language", default="es", help="Idioma de estudio (por defecto es).")

    def handle(self, *args, level, language, **opts):
        if level < 1 or level > 6:
            raise CommandError("--level debe estar entre 1 y 6.")

        total = syllabus_totals()[level]
        published = published_counts(language)[level]
        self.stdout.write(self.style.MIGRATE_HEADING(
            f"HSK {level} · {language}: {published}/{total} palabras publicadas"
        ))

        # 1. Publicación completa en el idioma.
        published_ids = _published(language, level).values_list("word_id", flat=True)
        missing_words = list(
            Word.objects.filter(hsk_level=level, retired_at__isnull=True)
            .exclude(pk__in=published_ids)
            .order_by("syllabus_order")
            .values_list("hanzi", flat=True)
        )
        if total == 0:
            self.stdout.write(self.style.ERROR("  Nivel sin palabras en el sílabo cargado."))

        # 2. Q-23: versiones publicadas sin revisor o con validaciones fallidas.
        bad_bases = (
            WordBaseVersion.objects.filter(
                status=VersionStatus.PUBLISHED, word__hsk_level=level, word__retired_at__isnull=True,
            )
            .filter(Q(published_by__isnull=True) | Q(validations__passed=False))
            .select_related("word")
            .prefetch_related("validations")
            .distinct()
        )
        bad_languages = (
            LanguageContentVersion.objects.filter(
                status=VersionStatus.PUBLISHED, language_id=language,
                word__hsk_level=level, word__retired_at__isnull=True,
            )
            .filter(Q(published_by__isnull=True) | Q(validations__passed=False))
            .select_related("word")
            .prefetch_related("validations")
            .distinct()
        )
        q23 = []
        for layer, versions in (("base", bad_bases), ("idioma", bad_languages)):
            for version in versions:
                reasons = []
                if version.published_by_id is None:
                    reasons.append("sin revisor")
                if any(not result.passed for result in version.validations.all()):
                    reasons.append("validación fallida")
                q23.append(f"{layer} {version.word.hanzi}: {', '.join(reasons)}")

        # 3. Audio de la palabra y de todos sus ejemplos.
        versions = list(_published(language, level).select_related("word", "base_version"))
        examples = defaultdict(list)
        rows = Example.objects.filter(
            sense__base_version_id__in=[v.base_version_id for v in versions]
        ).values_list("sense__base_version_id", "text_zh")
        for base_version_id, text in rows:
            examples[base_version_id].append(text)
        audio = audio_urls([v.word.hanzi for v in versions] + [t for texts in examples.values() for t in texts])
        missing_audio = []
        for version in versions:
            texts = [version.word.hanzi] + examples.get(version.base_version_id, [])
            if any(text not in audio for text in texts):
                missing_audio.append(version.word.hanzi)
        missing_audio = list(dict.fromkeys(missing_audio))

        # 4. Caracteres del nivel (lista de escritura y palabras) sin datos de trazos o sin
        #    enlazar: la ficha de cada palabra anima todos sus caracteres.
        needed = level_characters([level])
        linked = dict(Character.objects.filter(char__in=list(needed)).values_list("char", "has_stroke_data"))
        no_strokes = [
            char if char in linked else f"{char} (sin enlazar: falta load_characters)"
            for char in sorted(needed)
            if not linked.get(char, False)
        ]

        pending = len(missing_words) + len(q23) + len(missing_audio) + len(no_strokes)
        if total == 0:
            pending += 1

        def block(title: str, items: list[str]) -> None:
            self.stdout.write(f"  {title}: {len(items)}")
            for item in items[:SHOW]:
                self.stdout.write(f"    - {item}")
            if len(items) > SHOW:
                self.stdout.write(f"    … y {len(items) - SHOW} más")

        block("Sin publicar", missing_words)
        block("Q-23 (sin revisor o validación fallida)", q23)
        block("Sin audio", missing_audio)
        block("Sin datos de trazos", no_strokes)

        if pending:
            self.stdout.write(self.style.ERROR(f"NO LISTO: {pending} pendientes."))
            sys.exit(1)
        self.stdout.write(self.style.SUCCESS("LISTO"))
