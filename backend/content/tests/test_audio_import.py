"""Importación de audio ya sintetizado y audio por lectura de palabras sueltas (R-CON-13, R-IDI-08)."""
import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from content.models import AudioAsset
from content.services.environment import text_hash
from content.services.reading import reading_text, word_payloads
from hanzi_backend.testing import make_word
from ops.services import get_param

VOICE = "azure-xiaoxiao-dev-f0"


class ImportAudio(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.dest = self.tmp / "media"
        src = self.tmp / "eval"
        (src / "audio").mkdir(parents=True)
        for name in ("a", "b", "c"):
            (src / "audio" / f"{name}.mp3").write_bytes(name.encode() * 10)
        self.manifest = src / "manifest.json"
        self.manifest.write_text(json.dumps([
            {"zh": "长", "pinyin": "zhǎng", "kind": "palabra",
             "audio": {"xiaoxiao/plain": "audio/a.mp3", "xiaoxiao/ph": "audio/b.mp3"}},
            {"zh": "他长高了。", "pinyin": "tā zhǎng gāo le.", "kind": "ejemplo",
             "audio": {"xiaoxiao/plain": "audio/c.mp3"}},
        ], ensure_ascii=False), encoding="utf-8")

    def run_import(self, *extra):
        out = StringIO()
        with override_settings(AUDIO_LOCAL_DIR=self.dest):
            call_command("import_audio", str(self.manifest), "--voice", VOICE, *extra, stdout=out)
        return out.getvalue()

    def test_imports_plain_and_reading_audio_with_derived_path(self):
        self.run_import("--set-current")
        texts = set(AudioAsset.objects.filter(voice=VOICE).values_list("text", flat=True))
        self.assertEqual(texts, {"长", reading_text("长", "zhǎng"), "他长高了。"})
        asset = AudioAsset.objects.get(text=reading_text("长", "zhǎng"))
        self.assertEqual(asset.file, f"zh/{VOICE}/{text_hash(asset.text)}.mp3")
        self.assertEqual((self.dest / asset.file).read_bytes(), b"b" * 10)
        self.assertEqual(get_param("content.audio_voice"), VOICE)

    def test_import_is_idempotent(self):
        self.run_import()
        out = self.run_import()
        self.assertEqual(AudioAsset.objects.filter(voice=VOICE).count(), 3)
        self.assertIn("0 audios nuevos", out)

    def test_missing_file_aborts_without_rows(self):
        (self.manifest.parent / "audio" / "c.mp3").unlink()
        with self.assertRaises(CommandError):
            self.run_import()
        self.assertFalse(AudioAsset.objects.filter(voice=VOICE).exists())

    def test_voice_name_must_be_path_safe(self):
        with self.assertRaises(CommandError):
            call_command("import_audio", str(self.manifest), "--voice", "../x", stdout=StringIO())


@override_settings(AUDIO_BASE_URL="")
class ReadingSpecificWordAudio(TestCase):
    def test_homographs_get_their_own_audio_and_fall_back_to_hanzi(self):
        chang = make_word(1, 1, "长")
        zhang = make_word(1, 2, "长")
        chang.pinyin, zhang.pinyin = "cháng", "zhǎng"
        chang.save()
        zhang.save()
        AudioAsset.objects.create(text=reading_text("长", "zhǎng"), text_hash=text_hash(reading_text("长", "zhǎng")),
                                  spoken_language="zh", voice="v", file="zh/v/zhang.mp3")
        payloads = word_payloads([chang.pk, zhang.pk], "es")
        self.assertTrue(payloads[zhang.pk]["audio"].endswith("zh/v/zhang.mp3"))
        self.assertEqual(payloads[chang.pk]["audio"], f"zh/v/{text_hash('长')}.mp3")  # audio del hanzi
