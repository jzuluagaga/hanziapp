"""
Cola y ficha de la vista de revisión palabra por palabra (HU-E13-03, D-12, D-13).

Este módulo solo lee, salvo `revalidate_drafts`, que usa las validaciones que ya
existen. Publicar sigue siendo exclusivamente `editorial.publish_word`: aquí no
hay lógica de publicación (R-CON-05, R-CON-06, R-CON-07).
"""
from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Exists, OuterRef, Q

from languages.models import Language

from ..models import (
    LanguageContentVersion, ValidationResult, VersionStatus, Word, WordBaseVersion,
)
from ..pipeline.checks import BASE_CODES, LANGUAGE_CODES
from .editorial import draft_base, draft_language, published_base, published_language
from .environment import build_environment
from .reading import audio_urls, reading_text, word_audio
from .validation import validate_base, validate_language

REVIEW_LANGUAGE = "es"
ALL_CODES = [*BASE_CODES, *LANGUAGE_CODES]
VALIDATION_CHOICES = [("", "todas"), ("failed", "con validaciones fallidas"), ("clean", "sin validaciones fallidas")]
# Parámetros que viajan en la URL de la vista (y solo estos: se usan para volver desde el formulario de edición).
PARAMS = ("word", "after", "level", "validation", "code", "lang")


@dataclass(frozen=True)
class ReviewFilters:
    level: int | None = None
    validation: str = ""  # "", "failed" o "clean"
    code: str = ""
    lang: str = REVIEW_LANGUAGE

    @classmethod
    def from_params(cls, params) -> "ReviewFilters":
        level = (params.get("level") or "").strip()
        validation = params.get("validation") or ""
        code = params.get("code") or ""
        lang = params.get("lang") or REVIEW_LANGUAGE
        if not Language.objects.filter(code=lang).exists():
            lang = REVIEW_LANGUAGE
        return cls(
            level=int(level) if level in {str(n) for n in range(1, 7)} else None,
            validation=validation if validation in ("failed", "clean") else "",
            code=code if code in ALL_CODES else "",
            lang=lang,
        )

    def as_params(self) -> dict:
        out = {}
        if self.level:
            out["level"] = self.level
        if self.validation:
            out["validation"] = self.validation
        if self.code:
            out["code"] = self.code
        if self.lang != REVIEW_LANGUAGE:
            out["lang"] = self.lang
        return out

    @property
    def validation_filtered(self) -> bool:
        return bool(self.validation or self.code)


def clean_params(params) -> dict:
    """Solo los parámetros conocidos, para reconstruir la URL sin arrastrar nada más."""
    return {k: params[k] for k in PARAMS if params.get(k) not in (None, "")}


# ───────────────────────────── Cola (orden del sílabo)

def _failed_results(lang: str):
    """Validaciones fallidas de los borradores de una palabra (base e idioma), para usar como subconsulta."""
    return ValidationResult.objects.filter(passed=False).filter(
        Q(base_version__word=OuterRef("pk"), base_version__status=VersionStatus.DRAFT)
        | Q(language_version__word=OuterRef("pk"), language_version__status=VersionStatus.DRAFT,
            language_version__language_id=lang)
    )


def pending(lang: str = REVIEW_LANGUAGE):
    """Palabras vigentes con un borrador de base o del idioma: lo que hay por revisar."""
    base = WordBaseVersion.objects.filter(word=OuterRef("pk"), status=VersionStatus.DRAFT)
    language = LanguageContentVersion.objects.filter(word=OuterRef("pk"), language_id=lang, status=VersionStatus.DRAFT)
    return Word.objects.filter(retired_at__isnull=True).filter(Exists(base) | Exists(language))


def queue(filters: ReviewFilters):
    qs = pending(filters.lang)
    if filters.level:
        qs = qs.filter(hsk_level=filters.level)
    failed = _failed_results(filters.lang)
    if filters.validation == "failed":
        qs = qs.filter(Exists(failed))
    elif filters.validation == "clean":
        qs = qs.filter(~Exists(failed))
    if filters.code:
        qs = qs.filter(Exists(failed.filter(code=filters.code)))
    return qs.order_by("hsk_level", "syllabus_order")


def next_in_queue(filters: ReviewFilters, after: Word | None = None) -> Word | None:
    """Primera palabra de la cola, o la siguiente en el orden del sílabo después de `after`."""
    qs = queue(filters)
    if after is not None:
        qs = qs.filter(Q(hsk_level__gt=after.hsk_level)
                       | Q(hsk_level=after.hsk_level, syllabus_order__gt=after.syllabus_order))
    return qs.first()


def pending_in_level(level: int, lang: str = REVIEW_LANGUAGE) -> int:
    """«Faltan N por revisar en HSK X»: cuenta el nivel entero, sin filtros de validación."""
    return pending(lang).filter(hsk_level=level).count()


def has_drafts(word: Word, lang: str = REVIEW_LANGUAGE) -> bool:
    return word.retired_at is None and (draft_base(word) is not None or draft_language(word, lang) is not None)


def revalidate_drafts(word: Word, lang: str = REVIEW_LANGUAGE) -> None:
    """Vuelve a ejecutar las validaciones de los borradores (las mismas que usa el panel al guardar)."""
    env = build_environment()
    base = draft_base(word)
    if base:
        validate_base(base, env)
    language = draft_language(word, lang)
    if language:
        validate_language(language, env)


# ───────────────────────────── Ficha

def _validation_rows(version, codes) -> dict:
    stored = {r.code: r for r in version.validations.all()}
    rows = [
        {"code": c, "state": "unknown" if c not in stored else ("ok" if stored[c].passed else "failed"),
         "detail": stored[c].detail if c in stored else ""}
        for c in codes
    ]
    return {
        "validated": bool(stored),
        "rows": rows,
        "failed": [r["code"] for r in rows if r["state"] == "failed"],
    }


def build_card(word: Word, lang: str = REVIEW_LANGUAGE) -> dict:
    """Todo lo que la vista muestra de una palabra. Prefiere el borrador; si una capa no lo tiene, muestra la publicada."""
    base = draft_base(word)
    base_is_draft = base is not None
    base = base or published_base(word)
    language = draft_language(word, lang)
    language_is_draft = language is not None
    language = language or published_language(word, lang)

    meanings, translations = {}, {}
    if language is not None:
        meanings = {t.sense_id: t.text for t in language.sense_translations.all()}
        translations = {t.example_id: t for t in language.example_translations.all()}

    senses = []
    if base is not None:
        for s in base.senses.order_by("position").prefetch_related("examples"):
            senses.append({"sense": s, "meaning": meanings.get(s.pk, ""), "examples": list(s.examples.order_by("position"))})
    audio = audio_urls([word.hanzi, reading_text(word.hanzi, word.pinyin)]
                       + [e.text_zh for s in senses for e in s["examples"]])

    def audio_of(text, url=None):
        url = url or audio.get(text)
        return {"url": url, "placeholder": bool(url) and url.startswith("tts:")}

    for s in senses:
        s["examples"] = [
            {
                "zh": e.text_zh, "pinyin": e.pinyin, "audio": audio_of(e.text_zh),
                "translation": translations[e.pk].text if e.pk in translations else "",
                "stale": e.pk in translations and translations[e.pk].source_text != e.text_zh,
            }
            for e in s["examples"]
        ]

    layers = []
    if base is not None:
        layers.append({"key": "base", "title": "Base (chino)", "version": base, "is_draft": base_is_draft,
                       **_validation_rows(base, BASE_CODES)})
    if language is not None:
        layers.append({"key": "language", "title": f"Contenido en «{lang}»", "version": language,
                       "is_draft": language_is_draft, **_validation_rows(language, LANGUAGE_CODES)})
    failed_in_drafts = [c for layer in layers if layer["is_draft"] for c in layer["failed"]]

    return {
        "word": word,
        "word_audio": audio_of(word.hanzi, word_audio(audio, word.hanzi, word.pinyin)),
        "base": base, "base_is_draft": base_is_draft,
        "language": language, "language_is_draft": language_is_draft,
        # El idioma mostrado cuelga de otra base: publish_word lo rechazaría (R-CON-04, R-CON-05). Si es borrador,
        # traduce otra base; si es el publicado, le falta su borrador sobre la base nueva.
        "language_on_other_base": language is not None and base is not None and language.base_version_id != base.pk,
        "is_correction": base_is_draft and published_base(word) is not None,
        "senses": senses,
        "layers": layers,
        "failed_codes": failed_in_drafts,
        "has_draft": base_is_draft or language_is_draft,
    }
