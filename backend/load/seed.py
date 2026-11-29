"""
Prepara una base de CARGA con datos ficticios: las 5.400 palabras publicadas en español, sus mazos
del sistema y las cuentas de los estudiantes de prueba (Q-01, Q-06). Ver README.md.

    backend/.venv/bin/python load/seed.py                     # 5.400 palabras y 50 cuentas
    backend/.venv/bin/python load/seed.py --reset-progress    # vuelve a dejar las cuentas sin progreso
    backend/.venv/bin/python load/seed.py --wipe              # borra todo y vuelve a cargar

Se niega a correr si el nombre de la base no contiene «load», para que sea imposible tocar por
descuido la base de desarrollo del equipo (db.equipo.dev.sqlite3) o la de producción.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "load"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hanzi_backend.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.db import transaction  # noqa: E402
from django.utils import timezone  # noqa: E402

import fakedata  # noqa: E402
from analytics.models import Event  # noqa: E402
from content.models import (  # noqa: E402
    AudioAsset, Example, ExampleTranslation, LanguageContentVersion, Sense, SenseTranslation, Word, WordBaseVersion,
)
from content.services.environment import text_hash  # noqa: E402
from decks.models import Deck  # noqa: E402
from decks.services import build_system_decks  # noqa: E402
from ops import params  # noqa: E402
from users.services import profile_of, register  # noqa: E402

User = get_user_model()
VOICE = "carga"
BATCH = 1000


def require_load_database() -> str:
    name = str(settings.DATABASES["default"].get("NAME", ""))
    if "load" not in Path(name).name.lower():
        sys.exit(
            f"Me niego a correr: la base «{name}» no parece de carga (su nombre debe contener «load»).\n"
            "Ejemplo: DATABASE_URL=sqlite:///$PWD/load/load.sqlite3 o postgres://…/hanzi_load"
        )
    return name


def wipe() -> None:
    User.objects.filter(email__endswith="@carga.example").delete()
    Event.objects.all().delete()
    Deck.objects.all().delete()
    LanguageContentVersion.objects.all().delete()  # antes que las bases: las protege (PROTECT)
    Word.objects.all().delete()
    AudioAsset.objects.all().delete()


def load_content(words: list[dict]) -> None:
    """Palabras, base y contenido en español publicados, con audio de marcador. Todo con bulk_create."""
    now = timezone.now()
    Word.objects.bulk_create(
        [Word(hanzi=w["hanzi"], pinyin=w["pinyin"], hsk_level=w["level"], syllabus_order=w["order"]) for w in words],
        batch_size=BATCH,
    )
    word_id = {(lv, order): pk for pk, lv, order in Word.objects.values_list("pk", "hsk_level", "syllabus_order")}

    WordBaseVersion.objects.bulk_create(
        [WordBaseVersion(word_id=word_id[(w["level"], w["order"])], origin="manual", status="published", published_at=now)
         for w in words], batch_size=BATCH)
    base_id = dict(WordBaseVersion.objects.values_list("word_id", "pk"))

    senses = [(w, s) for w in words for s in w["senses"]]
    Sense.objects.bulk_create(
        [Sense(base_version_id=base_id[word_id[(w["level"], w["order"])]], position=s["position"], pos=s["pos"])
         for w, s in senses], batch_size=BATCH)
    sense_id = {(b, p): pk for pk, b, p in Sense.objects.values_list("pk", "base_version_id", "position")}

    Example.objects.bulk_create(
        [Example(sense_id=sense_id[(base_id[word_id[(w["level"], w["order"])]], s["position"])], position=i,
                 text_zh=e["zh"], pinyin=e["pinyin"])
         for w, s in senses for i, e in enumerate(s["examples"])], batch_size=BATCH)
    example_id = {(sn, p): pk for pk, sn, p in Example.objects.values_list("pk", "sense_id", "position")}

    LanguageContentVersion.objects.bulk_create(
        [LanguageContentVersion(word_id=word_id[(w["level"], w["order"])], language_id="es",
                                base_version_id=base_id[word_id[(w["level"], w["order"])]], origin="manual",
                                status="published", published_at=now) for w in words], batch_size=BATCH)
    lcv_id = dict(LanguageContentVersion.objects.values_list("word_id", "pk"))

    def ids(w, s):
        wid = word_id[(w["level"], w["order"])]
        return lcv_id[wid], sense_id[(base_id[wid], s["position"])]

    SenseTranslation.objects.bulk_create(
        [SenseTranslation(language_version_id=ids(w, s)[0], sense_id=ids(w, s)[1], text=s["meaning"]) for w, s in senses],
        batch_size=BATCH)
    ExampleTranslation.objects.bulk_create(
        [ExampleTranslation(language_version_id=ids(w, s)[0], example_id=example_id[(ids(w, s)[1], i)],
                            text=e["translation"], source_text=e["zh"])
         for w, s in senses for i, e in enumerate(s["examples"])], batch_size=BATCH)

    texts = {w["hanzi"] for w in words} | {e["zh"] for w, s in senses for e in s["examples"]}
    AudioAsset.objects.bulk_create(
        [AudioAsset(text=t, text_hash=(h := text_hash(t)), spoken_language="zh", voice=VOICE, file=f"zh/{VOICE}/{h}.mp3")
         for t in sorted(texts)], batch_size=BATCH)


def ensure_accounts(count: int, new_limit: int) -> int:
    created = 0
    for i in range(1, count + 1):
        user = User.objects.filter(email=fakedata.account_email(i)).first()
        if user is None:
            user = register(name=fakedata.account_name(i), email=fakedata.account_email(i), password=fakedata.PASSWORD,
                            policy_version=params.value("data_policy_version"), is_adult=True,
                            cohort=fakedata.COHORT, tz="America/Bogota")
            created += 1
        profile = profile_of(user)
        # Por la API el límite diario de nuevas llega a 50 (R-REP-06). Aquí se sube a mano para que cada estudiante
        # tenga tarjetas de sobra y pueda «responder sin parar»: con 10 al día se le acabarían en segundos.
        if profile.new_limit_recognition != new_limit:
            profile.new_limit_recognition = new_limit
            profile.save(update_fields=["new_limit_recognition"])
    return created


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--accounts", type=int, default=50, help="cuentas de estudiante a tener (50)")
    ap.add_argument("--new-limit", type=int, default=500, help="límite diario de nuevas de cada cuenta (500: todo HSK 1 y 2)")
    ap.add_argument("--wipe", action="store_true", help="borra contenido, mazos y cuentas de carga y vuelve a cargar")
    ap.add_argument("--reset-progress", action="store_true", help="recrea las cuentas: sin sesiones, respuestas ni repasos")
    args = ap.parse_args()

    name = require_load_database()
    print(f"Base de carga: {name}")
    t0 = time.time()

    if args.wipe:
        wipe()
        print("  borrado")
    elif args.reset_progress:
        User.objects.filter(email__endswith="@carga.example").delete()
        Event.objects.all().delete()
        print("  cuentas y eventos anteriores borrados")

    have = Word.objects.count()
    if have == 0:
        words = fakedata.build_words()
        with transaction.atomic():
            load_content(words)
        print(f"  {len(words)} palabras ficticias cargadas ({time.time() - t0:.0f} s)")
    elif have != fakedata.TOTAL_WORDS:
        sys.exit(f"La base ya tiene {have} palabras y no son las {fakedata.TOTAL_WORDS} de carga: usa --wipe.")
    else:
        print(f"  contenido ya cargado: {have} palabras")

    print("  mazos del sistema:", build_system_decks())
    created = ensure_accounts(args.accounts, args.new_limit)
    print(f"  cuentas: {args.accounts} listas ({created} nuevas), con {args.new_limit} nuevas por día "
          f"({fakedata.account_email(1)} … {fakedata.account_email(args.accounts)})")
    print(f"Listo en {time.time() - t0:.0f} s.")


if __name__ == "__main__":
    main()
