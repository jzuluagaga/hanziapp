"""
PRUEBA DE CARGA `load_dictionary_search` (HU-E07-01 criterio 5, Q-06 de Docs/06-calidad.md):
con las 5.400 palabras cargadas, la búsqueda del diccionario responde en 300 ms o menos en el
percentil 95.

No es parte de `manage.py test` (es lenta y depende del equipo): se corre antes de cada corte.
Siembra palabras ficticias publicadas, lanza consultas por hanzi, pinyin exacto, prefijo de pinyin y
significado contra `/api/v1/words/search` (dentro del proceso, sin red) y falla si el percentil
supera el tope. Como `seed_e2e`, se niega a correr salvo con DEBUG=True y una base `*load.dev.sqlite3`
o `*e2e.dev.sqlite3`, para que nunca siembre en la base del equipo ni en producción.

    DATABASE_URL=sqlite:///C:/ruta/hanzi.load.dev.sqlite3 DEBUG=True python manage.py migrate
    DATABASE_URL=... DEBUG=True python manage.py load_dictionary_search

SQLite no representa a producción: para el número que vale (PostgreSQL) úsese `--clients 50`.
"""
import math
import random
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.test.utils import override_settings
from rest_framework.test import APIClient

from content.models import Word
from decks.services import build_system_decks
from hanzi_backend.testing import make_word
from ops import params
from users.services import register

LOAD_EMAIL = "load@example.com"
LOAD_PASSWORD = "claveSegura-HanziApp-4821"
SUFFIXES = ("load.dev.sqlite3", "e2e.dev.sqlite3")


def database_allowed(name: str, debug: bool) -> bool:
    """La guardia: solo con DEBUG=True y una base de pruebas de carga o e2e."""
    return bool(debug) and str(name).endswith(SUFFIXES)


def percentile(values: list[float], p: float) -> float:
    """Rango más cercano: el valor bajo el cual queda el p % de las mediciones."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


class Command(BaseCommand):
    help = "PRUEBA DE CARGA: búsqueda del diccionario con las palabras cargadas (Q-06, HU-E07-01 #5)."

    def add_arguments(self, parser):
        parser.add_argument("--words", type=int, default=5400, help="palabras en la base (5.400)")
        parser.add_argument("--requests", type=int, default=300, help="búsquedas a medir")
        parser.add_argument("--clients", type=int, default=1, help="clientes simultáneos (1 en SQLite)")
        parser.add_argument("--max-ms", type=float, default=300, help="tope del percentil, en ms")
        parser.add_argument("--percentile", type=float, default=95)

    def seed(self, total: int):
        """Palabras ficticias y únicas (un carácter distinto cada una), repartidas en los 6 niveles."""
        have = Word.objects.count()
        per_level = math.ceil(total / 6)
        for n in range(have, total):
            level = min(n // per_level + 1, 6)
            make_word(level, n % per_level + 1, chr(0x4E00 + n), audio=False, examples=0, writing=False)
        build_system_decks()

    def account(self):
        user_model = get_user_model()
        if not user_model.objects.filter(email__iexact=LOAD_EMAIL).exists():
            register(name="Carga", email=LOAD_EMAIL, password=LOAD_PASSWORD,
                     policy_version=params.value("data_policy_version"), is_adult=True, tz="America/Bogota")
        return user_model.objects.get(email__iexact=LOAD_EMAIL)

    def queries(self, total: int, count: int) -> list[str]:
        rng = random.Random(7)  # fijo: la misma tanda de consultas en cada corrida
        words = list(Word.objects.values_list("hanzi", "pinyin", "hsk_level", "syllabus_order")[:total])
        out = []
        for i in range(count):
            hanzi, pinyin, _, _ = rng.choice(words)
            out.append([hanzi, pinyin, pinyin[:3], f"es-{hanzi}"][i % 4])
        return out

    def handle(self, *args, **opts):
        # El cliente interno de pruebas usa el host «testserver», que fuera de `manage.py test` Django rechaza (400).
        # No es CORS (eso es del navegador): aquí se permite solo durante este comando, que ya está acotado por la guardia.
        with override_settings(ALLOWED_HOSTS=["*"]):
            return self._handle(*args, **opts)

    def _handle(self, *args, **opts):
        name = str(settings.DATABASES["default"].get("NAME", ""))
        if not database_allowed(name, settings.DEBUG):
            raise CommandError("Solo con DEBUG=True y DATABASE_URL apuntando a un archivo *load.dev.sqlite3 o *e2e.dev.sqlite3.")

        self.seed(opts["words"])
        account = self.account()
        queries = self.queries(opts["words"], opts["requests"])

        def one(q: str) -> float:
            client = APIClient()
            client.force_authenticate(account)
            t0 = time.perf_counter()
            res = client.get("/api/v1/words/search", {"q": q})
            ms = (time.perf_counter() - t0) * 1000
            if res.status_code != 200:
                raise CommandError(f"La búsqueda {q!r} devolvió {res.status_code}")
            return ms

        def one_in_thread(q: str) -> float:
            try:
                return one(q)
            finally:
                close_old_connections()  # cada hilo tiene su conexión: se cierra al terminar

        started = time.perf_counter()
        if opts["clients"] <= 1:
            # Un solo cliente: en el hilo principal y sin hilos extra (así también corre dentro de una prueba,
            # donde la base en memoria tiene una transacción abierta que otro hilo no puede leer).
            times = [one(q) for q in queries]
        else:
            with ThreadPoolExecutor(max_workers=opts["clients"]) as pool:
                times = list(pool.map(one_in_thread, queries))
        total_s = time.perf_counter() - started

        p = percentile(times, opts["percentile"])
        self.stdout.write(
            f"[LOAD] load_dictionary_search: {Word.objects.count()} palabras, {len(times)} búsquedas, "
            f"{opts['clients']} cliente(s), {total_s:.1f} s en total\n"
            f"[LOAD] mediana {statistics.median(times):.0f} ms · p{opts['percentile']:g} {p:.0f} ms · "
            f"máximo {max(times):.0f} ms · tope {opts['max_ms']:g} ms"
        )
        if p > opts["max_ms"]:
            raise CommandError(f"Q-06 no se cumple: p{opts['percentile']:g} = {p:.0f} ms > {opts['max_ms']:g} ms")
        self.stdout.write(self.style.SUCCESS("[LOAD] Q-06 cumplido"))
