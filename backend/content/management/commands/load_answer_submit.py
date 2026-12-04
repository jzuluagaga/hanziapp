"""
PRUEBA DE CARGA `load_answer_submit` (Q-01 de Docs/06-calidad.md): guardar una respuesta responde en
300 ms o menos en el percentil 95, con 50 estudiantes respondiendo a la vez. Se corre antes de cada corte.

Siembra palabras ficticias publicadas y N estudiantes; cada uno abre una sesión de lectura y responde sus
primeras tarjetas con `POST /api/v1/answers` (dentro del proceso, sin red). Solo se miden esos envíos.
Falla si algún envío no devuelve 2xx o si el percentil supera el tope.

Como `seed_e2e`, se niega a correr salvo con DEBUG=True y una base `*load.dev.sqlite3` o `*e2e.dev.sqlite3`.
Hace falta una base propia y nueva (la crea `migrate` al apuntar DATABASE_URL a un archivo que no existe):

    DATABASE_URL=sqlite:///C:/ruta/hanzi.load.dev.sqlite3 DEBUG=True python manage.py migrate
    DATABASE_URL=... DEBUG=True python manage.py load_answer_submit            # un cliente a la vez
    DATABASE_URL=postgres://... python manage.py load_answer_submit --clients 50   # la cifra que vale

SQLite admite una sola escritura a la vez: con varios clientes aparecerán «database is locked», que
no son un defecto de la aplicación. La cifra de Q-01 se mide contra PostgreSQL.
"""
import math
import statistics
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.test.utils import override_settings
from rest_framework.test import APIClient

from content.management.commands.load_dictionary_search import database_allowed, percentile
from content.models import Word
from decks.services import build_system_decks
from hanzi_backend.testing import make_word
from ops import params
from users.services import register

PASSWORD = "claveSegura-HanziApp-4821"


class Command(BaseCommand):
    help = "PRUEBA DE CARGA: guardar respuestas con estudiantes simultáneos (Q-01)."

    def add_arguments(self, parser):
        parser.add_argument("--students", type=int, default=50, help="estudiantes (50)")
        parser.add_argument("--answers", type=int, default=8, help="respuestas por estudiante (máx. 10: límite de nuevas)")
        parser.add_argument("--clients", type=int, default=1, help="simultáneos (1 en SQLite; 50 en PostgreSQL)")
        parser.add_argument("--max-ms", type=float, default=300, help="tope del percentil, en ms")
        parser.add_argument("--percentile", type=float, default=95)
        parser.add_argument("--words", type=int, default=40)

    def seed_words(self, total: int):
        for n in range(Word.objects.count(), total):
            make_word(1, n + 1, chr(0x4E00 + n), audio=False, examples=0, writing=False)
        build_system_decks()

    def accounts(self, count: int):
        user_model = get_user_model()
        out = []
        for i in range(count):
            email = f"load{i}@example.com"
            if not user_model.objects.filter(email__iexact=email).exists():
                register(name=f"Carga {i}", email=email, password=PASSWORD,
                         policy_version=params.value("data_policy_version"), is_adult=True, tz="America/Bogota")
            out.append(user_model.objects.get(email__iexact=email))
        return out

    def open_sessions(self, accounts):
        """Cada estudiante abre su sesión antes de medir: aquí solo se prepara."""
        sessions = []
        for account in accounts:
            client = APIClient()
            client.force_authenticate(account)
            res = client.post("/api/v1/sessions", {"scope": {"type": "all_due"}, "skill": "recognition"}, format="json")
            session = (res.json() or {}).get("session") if res.status_code in (200, 201) else None
            if session:
                sessions.append((account, session))
        return sessions

    def handle(self, *args, **opts):
        # El cliente interno de pruebas usa el host «testserver», que fuera de `manage.py test` Django rechaza (400).
        # No es CORS (eso es del navegador): aquí se permite solo durante este comando, que ya está acotado por la guardia.
        with override_settings(ALLOWED_HOSTS=["*"]):
            return self._handle(*args, **opts)

    def _handle(self, *args, **opts):
        name = str(settings.DATABASES["default"].get("NAME", ""))
        if not database_allowed(name, settings.DEBUG):
            raise CommandError("Solo con DEBUG=True y DATABASE_URL apuntando a un archivo *load.dev.sqlite3 o *e2e.dev.sqlite3.")

        self.seed_words(opts["words"])
        sessions = self.open_sessions(self.accounts(opts["students"]))
        if not sessions:
            raise CommandError("Ningún estudiante pudo abrir una sesión: ¿hay palabras publicadas y la cuenta tiene derecho?")

        def run(item):
            account, session = item
            client = APIClient()
            client.force_authenticate(account)
            out = []
            for card in session["cards"][: opts["answers"]]:
                body = {"client_id": str(uuid.uuid4()), "session_id": session["id"], "position": card["position"],
                        "unit": card["unit"], "grade": "pass"}
                t0 = time.perf_counter()
                res = client.post("/api/v1/answers", body, format="json")
                out.append(((time.perf_counter() - t0) * 1000, res.status_code))
            return out

        def run_in_thread(item):
            try:
                return run(item)
            finally:
                close_old_connections()

        started = time.perf_counter()
        if opts["clients"] <= 1:
            results = [run(item) for item in sessions]  # sin hilos extra: también corre dentro de una prueba
        else:
            with ThreadPoolExecutor(max_workers=opts["clients"]) as pool:
                results = list(pool.map(run_in_thread, sessions))
        total_s = time.perf_counter() - started

        flat = [r for per_student in results for r in per_student]
        times = [ms for ms, _ in flat]
        failed = [status for _, status in flat if not 200 <= status < 300]
        p = percentile(times, opts["percentile"])
        self.stdout.write(
            f"[LOAD] load_answer_submit: {len(sessions)} estudiantes, {len(times)} respuestas, "
            f"{opts['clients']} cliente(s), {total_s:.1f} s en total\n"
            f"[LOAD] mediana {statistics.median(times):.0f} ms · p{opts['percentile']:g} {p:.0f} ms · "
            f"máximo {max(times):.0f} ms · tope {opts['max_ms']:g} ms · fallidas {len(failed)}"
        )
        if failed:
            raise CommandError(f"Q-01 no se cumple: {len(failed)} envíos no devolvieron 2xx (estados: {sorted(set(failed))})")
        if p > opts["max_ms"]:
            raise CommandError(f"Q-01 no se cumple: p{opts['percentile']:g} = {p:.0f} ms > {opts['max_ms']:g} ms")
        self.stdout.write(self.style.SUCCESS("[LOAD] Q-01 cumplido"))
