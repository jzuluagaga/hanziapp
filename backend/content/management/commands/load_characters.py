"""
Paso 3 de 08-contenido.md §2 (R-CON-12): enlaza los datos de trazos de la lista
de escritura y copia al frontend solo los JSON de los niveles pedidos.

- Recorre los caracteres con `writing_level` de los niveles indicados.
- Actualiza `has_stroke_data` según exista `<carácter>.json` en la carpeta.
- Nunca toca `writing_level` ni `writing_order` (los gestiona load_writing_list).
- Repetible: una segunda ejecución no reescribe nada si nada cambió.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from content.models import Character


def default_out() -> Path:
    return Path(settings.BASE_DIR).parent / "frontend" / "public" / "strokes"


class Command(BaseCommand):
    help = "Marca los caracteres de la lista de escritura con datos de trazos y copia sus JSON (R-CON-12)."

    def add_arguments(self, parser):
        parser.add_argument("source", help="Carpeta con los JSON de hanzi-writer-data (<carácter>.json).")
        parser.add_argument("--level", type=int, action="append", required=True, dest="levels",
                            help="Nivel HSK de la lista de escritura. Repetible.")
        parser.add_argument("--out", default=str(default_out()),
                            help="Destino de los JSON (por defecto frontend/public/strokes).")

    @transaction.atomic
    def handle(self, *args, source, levels, out, **opts):
        levels = sorted(set(levels))
        if any(lvl < 1 or lvl > 6 for lvl in levels):
            raise CommandError("--level debe estar entre 1 y 6.")
        src = Path(source)
        if not src.is_dir():
            raise CommandError(f"No existe la carpeta {src}.")
        chars = list(
            Character.objects.filter(writing_level__in=levels)
            .order_by("writing_level", "writing_order", "char")
        )
        for lvl in levels:
            if not any(c.writing_level == lvl for c in chars):
                raise CommandError(
                    f"HSK {lvl}: no hay caracteres con writing_level. Ejecuta antes load_writing_list."
                )

        out_dir = Path(out)
        out_dir.mkdir(parents=True, exist_ok=True)
        changed = copied = 0
        missing: list[str] = []
        for ch in chars:
            file = src / f"{ch.char}.json"
            has_data = file.is_file()
            if ch.has_stroke_data != has_data:
                ch.has_stroke_data = has_data
                ch.save(update_fields=["has_stroke_data"])
                changed += 1
            if not has_data:
                missing.append(f"{ch.char}(HSK {ch.writing_level})")
                continue
            target = out_dir / file.name
            data = file.read_bytes()
            if not target.exists() or target.read_bytes() != data:
                target.write_bytes(data)
                copied += 1

        with_data = len(chars) - len(missing)
        self.stdout.write(self.style.SUCCESS(
            f"Caracteres con datos: {with_data} de {len(chars)}. "
            f"Filas actualizadas: {changed}. Archivos copiados: {copied}."
        ))
        for lvl in levels:
            self.stdout.write(f"  HSK {lvl}: {sum(1 for c in chars if c.writing_level == lvl)}")
        if missing:
            self.stdout.write(self.style.WARNING(
                f"Sin datos de trazos ({len(missing)}): {' '.join(missing)}"
            ))
