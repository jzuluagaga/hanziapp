"""
Importa audio ya sintetizado (archivos MP3 y su manifiesto) como `AudioAsset`, sin
llamar al proveedor de voz (R-CON-13, R-IDI-08).

El manifiesto es una lista JSON de textos; cada uno trae `zh`, `pinyin`, `kind`
("palabra" o "ejemplo") y `audio`, que mapea una variante a la ruta del archivo
relativa al manifiesto:

  - `<variante>/plain`: audio del texto tal cual, guardado con el texto `zh`.
  - `<variante>/ph`: audio de una palabra suelta con el pinyin del sílabo forzado,
    guardado con el texto `reading_text(zh, pinyin)` (por ejemplo `长|zhǎng`).

Cada archivo se copia a `AUDIO_LOCAL_DIR/zh/<voz>/<huella>.mp3`, la misma ruta que
tendría en R2 (09-arquitectura.md §5). Repetirlo no crea filas ni copia nada nuevo.

Uso:
  python manage.py import_audio ~/tts-eval/hsk1-3/manifest.json \\
      ~/tts-eval/hsk1-3/palabras_manifest.json --voice azure-xiaoxiao-dev-f0 --set-current
"""
import json
import re
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from content.models import AudioAsset
from content.services.environment import text_hash
from content.services.reading import reading_text
from ops.models import Parameter

VOICE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,98}$")


class Command(BaseCommand):
    help = "Importa audio ya sintetizado (MP3 y manifiesto) como AudioAsset, sin llamar al proveedor."

    def add_arguments(self, parser):
        parser.add_argument("manifests", nargs="+", help="Archivos manifest.json.")
        parser.add_argument("--voice", required=True,
                            help="Nombre de la voz en AudioAsset, p. ej. azure-xiaoxiao-dev-f0.")
        parser.add_argument("--variant", default="xiaoxiao", help="Clave de variante dentro de `audio` en el manifiesto.")
        parser.add_argument("--set-current", action="store_true",
                            help="Fija content.audio_voice a esta voz (la vigente).")

    def handle(self, *args, manifests, voice, variant, set_current, **opts):
        if not VOICE_RE.match(voice):
            raise CommandError("La voz debe ser minúsculas, dígitos y guiones (se usa en la ruta del archivo).")
        dest_root = Path(settings.AUDIO_LOCAL_DIR)
        items = []  # (texto, archivo origen)
        for m in manifests:
            path = Path(m).expanduser()
            base = path.parent
            for e in json.loads(path.read_text(encoding="utf-8")):
                audio = e.get("audio", {})
                if f"{variant}/plain" in audio:
                    items.append((e["zh"], base / audio[f"{variant}/plain"]))
                if f"{variant}/ph" in audio and e.get("kind") == "palabra":
                    items.append((reading_text(e["zh"], e["pinyin"]), base / audio[f"{variant}/ph"]))
        missing = [str(src) for _, src in items if not src.is_file()]
        if missing:
            raise CommandError(f"Faltan {len(missing)} archivos, p. ej. {missing[:3]}")

        existing = set(AudioAsset.objects.filter(spoken_language="zh", voice=voice).values_list("text_hash", flat=True))
        new, copied, seen = [], 0, set()
        for text, src in items:
            h = text_hash(text)
            if h in existing or h in seen:
                continue
            seen.add(h)
            rel = f"zh/{voice}/{h}.mp3"
            dest = dest_root / rel
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
                copied += 1
            new.append(AudioAsset(text=text, text_hash=h, spoken_language="zh", voice=voice, file=rel))
        with transaction.atomic():
            AudioAsset.objects.bulk_create(new)
            if set_current:
                Parameter.objects.update_or_create(key="content.audio_voice", defaults={"value": voice})
        self.stdout.write(self.style.SUCCESS(
            f"{len(new)} audios nuevos en la voz {voice} ({copied} archivos copiados a {dest_root}); "
            f"{len(items) - len(new)} ya existían o se repetían."
            + (f" Voz vigente: {voice}." if set_current else "")))
