"""
Diagnóstico de una ruta lenta: cuántas consultas hace y cuáles pesan más, con `connection.queries` (sin instalar nada).
Una petición cada vez, sin concurrencia: separa lo que cuesta la ruta de lo que cuesta la cola del servidor. Ver README.md.

    DATABASE_URL=… backend/.venv/bin/python load/profile_queries.py            # respuestas, inicio de sesión y búsquedas
    DATABASE_URL=… backend/.venv/bin/python load/profile_queries.py --repeat 50

Usa la cuenta estudiante001 de `seed.py`, con JWT real, y el cliente de pruebas de DRF (no hace falta servidor). Solo corre contra una
base de carga.
"""
from __future__ import annotations

import argparse
import re
import statistics
import time
import uuid
from collections import defaultdict

import seed  # prepara Django y trae la guarda de «solo bases de carga»

import fakedata
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken


def shape(sql: str) -> str:
    """El SQL sin valores, para agrupar las repetidas: «SELECT … WHERE id = ?»."""
    sql = re.sub(r"'[^']*'", "?", sql)
    sql = re.sub(r"\b\d+\b", "?", sql)
    sql = re.sub(r"IN \([?, ]+\)", "IN (?)", sql)
    return re.sub(r"\s+", " ", sql)[:150]


def measure(label: str, call, repeat: int) -> None:
    walls, counts, db_times, by_shape = [], [], [], defaultdict(lambda: [0, 0.0])
    status = None
    call()  # la primera vez calienta cachés y conexiones
    for _ in range(repeat):
        with CaptureQueriesContext(connection) as ctx:
            t0 = time.perf_counter()
            status = call().status_code
            walls.append((time.perf_counter() - t0) * 1000)
        counts.append(len(ctx))
        db_times.append(sum(float(q["time"]) for q in ctx.captured_queries) * 1000)
        for q in ctx.captured_queries:
            entry = by_shape[shape(q["sql"])]
            entry[0] += 1
            entry[1] += float(q["time"]) * 1000
    print(f"\n{label}  (HTTP {status}, media de {repeat})")
    print(f"  {statistics.mean(walls):6.1f} ms en total · {statistics.mean(counts):5.1f} consultas · "
          f"{statistics.mean(db_times):6.1f} ms en base · {statistics.mean(walls) - statistics.mean(db_times):6.1f} ms en Python")
    for sql, (n, ms) in sorted(by_shape.items(), key=lambda kv: -kv[1][1])[:4]:
        print(f"    {ms / repeat:6.2f} ms · {n / repeat:4.1f} veces · {sql}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repeat", type=int, default=20)
    args = ap.parse_args()
    print(f"Base de carga: {seed.require_load_database()}")

    user = get_user_model().objects.get(email=fakedata.account_email(1))
    # Host permitido y esquema https: con DEBUG apagado el servidor redirige el http (SECURE_SSL_REDIRECT).
    client = APIClient(SERVER_NAME="localhost", **{"wsgi.url_scheme": "https"})
    # Con credencial JWT real, para que cuente también lo que cuesta autenticar cada petición.
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    state: dict = {}

    def start():
        r = client.post("/api/v1/sessions", {"scope": {"type": "all_due"}, "skill": "recognition", "force": True}, format="json")
        state.update(session=r.json()["session"])
        return r

    def answer(grade):
        def call():
            s = state["session"]
            if s is None or s["position"] >= len(s["cards"]):
                start()
                s = state["session"]
            card = s["cards"][s["position"]]
            r = client.post("/api/v1/answers", {"client_id": str(uuid.uuid4()), "session_id": s["id"], "position": s["position"],
                                                 "unit": card["unit"], "grade": grade}, format="json")
            reply = r.json()["session"]
            for added in reply["cards_added"]:
                s["cards"].insert(added["position"], added)
            s["position"] = reply["position"]
            if reply["status"] != "active":
                state["session"] = None
            return r
        return call

    measure("POST /api/v1/sessions  (empezar a estudiar)", start, args.repeat)
    measure("POST /api/v1/answers   (Recordé)", answer("pass"), args.repeat)
    measure("POST /api/v1/answers   (No recordé: inserta un refuerzo)", answer("fail"), args.repeat)

    words = fakedata.build_words()
    first = words[1000]
    samples = {
        "hanzi": first["hanzi"][:1],
        "pinyin con tonos": first["pinyin"],
        "pinyin sin tonos": fakedata.strip_tones(first["pinyin"]),
        "significado": first["senses"][0]["meaning"].split(";")[0],
    }
    for kind, q in samples.items():
        measure(f"GET  /api/v1/words/search?q={q!r}  ({kind})", lambda q=q: client.get("/api/v1/words/search", {"q": q}), args.repeat)


if __name__ == "__main__":
    main()
