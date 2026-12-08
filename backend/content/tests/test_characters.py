"""Datos de trazos de la lista de escritura (R-CON-12): comando load_characters."""
import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from content.models import Character
from hanzi_backend.testing import make_word


def write_json(folder: Path, char: str, data: dict | None = None) -> None:
    (folder / f"{char}.json").write_text(
        json.dumps(data or {"strokes": [], "medians": []}), encoding="utf-8"
    )


class LoadCharacters(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "data"
        self.source.mkdir()
        self.out = Path(self.tmp.name) / "strokes"

    def run_command(self, *levels: int) -> str:
        stdout = StringIO()
        args = ["load_characters", str(self.source), "--out", str(self.out)]
        for lvl in levels:
            args += ["--level", str(lvl)]
        call_command(*args, stdout=stdout)
        return stdout.getvalue()

    def test_load_characters_marks_stroke_data(self):
        with_data = Character.objects.create(char="一", writing_level=1, writing_order=1, has_stroke_data=False)
        without_data = Character.objects.create(char="二", writing_level=1, writing_order=2, has_stroke_data=False)
        write_json(self.source, "一")

        output = self.run_command(1)

        with_data.refresh_from_db()
        without_data.refresh_from_db()
        self.assertTrue(with_data.has_stroke_data)
        self.assertFalse(without_data.has_stroke_data)
        self.assertEqual((with_data.writing_level, with_data.writing_order), (1, 1))
        self.assertIn("Sin datos de trazos", output)
        self.assertIn("二", output)

    def test_load_characters_is_idempotent(self):
        Character.objects.create(char="一", writing_level=1, writing_order=1, has_stroke_data=False)
        write_json(self.source, "一")

        self.run_command(1)
        output = self.run_command(1)

        self.assertIn("Filas creadas o actualizadas: 0", output)
        self.assertIn("Archivos copiados: 0", output)

    def test_load_characters_copies_only_needed_files(self):
        Character.objects.create(char="一", writing_level=1, writing_order=1, has_stroke_data=False)
        other_level = Character.objects.create(char="爱", writing_level=2, writing_order=1, has_stroke_data=False)
        outside = Character.objects.create(char="龙", writing_level=None, has_stroke_data=False)
        for char in ("一", "爱", "龙"):
            write_json(self.source, char)

        self.run_command(1)

        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["一.json"])
        other_level.refresh_from_db()
        outside.refresh_from_db()
        self.assertFalse(other_level.has_stroke_data)
        self.assertFalse(outside.has_stroke_data)

    def test_load_characters_covers_word_characters(self):
        # La ficha anima todos los caracteres de la palabra, no solo los de la lista de escritura.
        Character.objects.create(char="一", writing_level=1, writing_order=1, has_stroke_data=False)
        make_word(1, 1, "猫咪", publish=None, writing=False)
        make_word(2, 1, "龙", publish=None, writing=False)
        for char in ("一", "猫", "龙"):
            write_json(self.source, char)

        output = self.run_command(1)

        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["一.json", "猫.json"])
        cat = Character.objects.get(char="猫")
        self.assertTrue(cat.has_stroke_data)
        self.assertIsNone(cat.writing_level)
        self.assertFalse(Character.objects.get(char="咪").has_stroke_data)
        self.assertFalse(Character.objects.filter(char="龙").exists())
        self.assertIn("咪(HSK 1)", output)
