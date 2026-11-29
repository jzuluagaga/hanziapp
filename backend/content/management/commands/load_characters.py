"""
Paso 3 de 08-contenido.md §2 (R-CON-12): enlaza los datos de trazos de los niveles
pedidos y copia al frontend solo los JSON que esos niveles necesitan.

- Recorre los caracteres de la lista de escritura de esos niveles (`writing_level`)
  y los de sus palabras del sílabo: la ficha de cada palabra anima todos sus
  caracteres, estén o no en la lista de escritura.
- Crea la fila de `Character` que falte (sin `writing_level`) y actualiza
  `has_stroke_data` según exista `<carácter>.json` en la carpeta.
- Nunca toca `writing_level` ni `writing_order` (los gestiona load_writing_list).
- Repetible: una segunda ejecución no reescribe nada si nada cambió.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from content.models import Character
from content.services.reading import level_characters


def default_out() -> Path:
    return Path(settings.BASE_DIR).parent / "frontend" / "public" / "strokes"


class Command(BaseCommand):
    help = "Enlaza los datos de trazos de los niveles pedidos y copia sus JSON (R-CON-12)."

    def add_arguments(self, parser):
        parser.add_argument("source", help="Carpeta con los JSON de hanzi-writer-data (<carácter>.json).")
        parser.add_argument("--level", type=int, action="append", required=True, dest="levels",
                            help="Nivel HSK. Repetible.")
        parser.add_argument("--out", default=str(default_out()),
                            help="Destino de los JSON (por defecto frontend/public/strokes).")

    def handle(self, *args, source, levels, out, **opts):
        levels = sorted(set(levels))
        if any(lvl < 1 or lvl > 6 for lvl in levels):
            raise CommandError("--level debe estar entre 1 y 6.")
        src = Path(source)
        if not src.is_dir():
            raise CommandError(f"No existe la carpeta {src}.")
        listed_levels = set(
            Character.objects.filter(writing_level__in=levels).values_list("writing_level", flat=True)
        )
        for lvl in levels:
            if lvl not in listed_levels:
                raise CommandError(
                    f"HSK {lvl}: no hay caracteres con writing_level. Ejecuta antes load_writing_list."
                )

        first = level_characters(levels)
        files = {char: src / f"{char}.json" for char in first}
        has = {char: file.is_file() for char, file in files.items()}

        # Base de datos primero y en una transacción; los archivos se copian después.
        changed = 0
        with transaction.atomic():
            existing = Character.objects.in_bulk(list(first))
            for char in first:
                row = existing.get(char)
                if row is None:
                    Character.objects.create(char=char, has_stroke_data=has[char])
                    changed += 1
                elif row.has_stroke_data != has[char]:
                    row.has_stroke_data = has[char]
                    row.save(update_fields=["has_stroke_data"])
                    changed += 1

        out_dir = Path(out)
        out_dir.mkdir(parents=True, exist_ok=True)
        copied = 0
        for char, file in files.items():
            if not has[char]:
                continue
            target = out_dir / file.name
            data = file.read_bytes()
            if not target.exists() or target.read_bytes() != data:
                target.write_bytes(data)
                copied += 1

        missing = [f"{char}(HSK {first[char]})" for char in sorted(first, key=lambda c: (first[c], c)) if not has[char]]
        self.stdout.write(self.style.SUCCESS(
            f"Caracteres con datos: {len(first) - len(missing)} de {len(first)}. "
            f"Filas creadas o actualizadas: {changed}. Archivos copiados: {copied}."
        ))
        for lvl in levels:
            self.stdout.write(f"  HSK {lvl}: {sum(1 for v in first.values() if v == lvl)} caracteres nuevos en el nivel")
        if missing:
            self.stdout.write(self.style.WARNING(
                f"Sin datos de trazos ({len(missing)}): {' '.join(missing)}"
            ))
