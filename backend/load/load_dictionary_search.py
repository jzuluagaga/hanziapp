"""
load_dictionary_search · Q-06 (06-calidad.md): la búsqueda responde rápido con las 5.400 palabras cargadas.

Estudiantes con su cuenta buscan por hanzi, por pinyin (con y sin tonos, entero o el comienzo) y por significado,
sobre la base de carga de `seed.py`. Umbral: p95 de `GET /api/v1/words/search` ≤ 300 ms.

    load/.venv/bin/locust -f load/load_dictionary_search.py --headless -u 20 -r 5 -t 90s --reset-stats --host http://127.0.0.1:8000

Variables (todas opcionales): LOAD_HOST, LOAD_ACCOUNTS (50), SEARCH_WAIT_MIN (0,5) y SEARCH_WAIT_MAX (2): segundos entre
búsquedas de cada estudiante. Detalles en README.md.
"""
from __future__ import annotations

import os
import random

import gevent
from locust import HttpUser, between, events, task

import common
import fakedata

SCENARIO = "load_dictionary_search"
METHOD, ENDPOINT = "GET", "/api/v1/words/search"
P95_LIMIT_MS = 300  # Q-06
WAIT_MIN = float(os.getenv("SEARCH_WAIT_MIN", "0.5"))
WAIT_MAX = float(os.getenv("SEARCH_WAIT_MAX", "2"))

# Las mismas 5.400 palabras ficticias que sembró seed.py (determinista), de donde salen las consultas.
QUERIES = fakedata.search_queries(fakedata.build_words())


class LoadDictionarySearchStudent(HttpUser):
    host = common.HOST
    wait_time = between(WAIT_MIN, WAIT_MAX)

    def on_start(self):
        index = common.claim_account()
        self.ready = index is not None and common.login(self, index)

    @task
    def search(self):
        if not self.ready:
            return gevent.sleep(5)
        with self.client.get(ENDPOINT, params={"q": random.choice(QUERIES)}, name=ENDPOINT, catch_response=True) as r:
            if r.status_code != 200:
                return r.failure(f"{r.status_code}: {r.text[:120]}")
            try:
                data = r.json()
            except ValueError:
                return r.failure(f"respuesta no JSON: {r.text[:120]}")
            if isinstance(data, list):
                r.success()
            else:
                r.failure("la respuesta no es una lista")


@events.quitting.add_listener
def _verdict(environment, **_):
    if not common.verdict(environment, SCENARIO, METHOD, ENDPOINT, P95_LIMIT_MS):
        environment.process_exit_code = 1
