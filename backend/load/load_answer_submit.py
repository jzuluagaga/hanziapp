"""
load_answer_submit · Q-01 (06-calidad.md): guardar una respuesta es rápido.

50 estudiantes, cada uno con su cuenta, inician una sesión de lectura y responden con ritmo humano (una respuesta
cada 3 s, D-50). Umbral: p95 de `POST /api/v1/answers` ≤ 300 ms. Los inicios de sesión y de sesión de estudio se miden aparte y no cuentan.

    load/.venv/bin/locust -f load/load_answer_submit.py --headless -u 50 -r 5 -t 2m --reset-stats --host http://127.0.0.1:8000

Variables (todas opcionales): LOAD_HOST, LOAD_ACCOUNTS (50), THINK_TIME (segundos entre respuestas; 3 por D-50,
0 = sin parar, prueba de capacidad),
FAIL_RATE (proporción de «No recordé»; 0,15). Detalles en README.md.
"""
from __future__ import annotations

import os
import random
import uuid

import gevent
from locust import HttpUser, constant, events, task

import common

SCENARIO = "load_answer_submit"
METHOD, ENDPOINT = "POST", "/api/v1/answers"
P95_LIMIT_MS = 300  # Q-01
THINK_TIME = float(os.getenv("THINK_TIME", "3"))  # D-50: Q-01 se mide con ritmo humano
FAIL_RATE = float(os.getenv("FAIL_RATE", "0.15"))  # con «No recordé» el servidor inserta un refuerzo (R-REP-05)

exhausted: list[int] = []  # estudiantes que se quedaron sin tarjetas nuevas


class LoadAnswerSubmitStudent(HttpUser):
    host = common.HOST
    wait_time = constant(THINK_TIME)

    def on_start(self):
        self.index = common.claim_account()
        self.ready = self.index is not None and common.login(self, self.index)
        self.session_id = None
        self.pending = None           # respuesta que no se pudo confirmar: se reenvía igual, con su client_id (R-SES-04)
        self.cards: list[dict] = []   # el índice de la lista es la posición de la tarjeta, como en el servidor
        self.position = 0

    def start_session(self):
        # `force` descarta una sesión que haya quedado abierta de una prueba anterior (R-SES-05).
        with self.client.post("/api/v1/sessions", json={"scope": {"type": "all_due"}, "skill": "recognition", "force": True},
                              name="/api/v1/sessions", catch_response=True) as r:
            if r.status_code not in (200, 201):
                r.failure(f"{r.status_code}: {r.text[:120]}")
                return gevent.sleep(1)  # un cliente real reintenta
            try:
                session = r.json().get("session")
            except (ValueError, AttributeError):
                r.failure(f"respuesta inesperada: {r.text[:120]}")
                return gevent.sleep(1)
            r.success()
        if session is None:  # nada pendiente: a este estudiante se le acabaron las tarjetas del día
            if self.index not in exhausted:
                exhausted.append(self.index)
            return gevent.sleep(5)
        self.session_id, self.cards, self.position = session["id"], list(session["cards"]), session["position"]

    @task
    def respond(self):
        if not self.ready:
            return gevent.sleep(5)
        if self.pending is None and self.session_id is None:
            return self.start_session()
        if self.pending is None:
            if self.position >= len(self.cards):  # sesión sin tarjetas por responder: se pide otra
                self.session_id = None
                return self.start_session()
            card = self.cards[self.position]
            self.pending = {"client_id": str(uuid.uuid4()), "session_id": self.session_id, "position": self.position,
                            "unit": card["unit"], "grade": "fail" if random.random() < FAIL_RATE else "pass"}
        with self.client.post(ENDPOINT, json=self.pending, name=ENDPOINT, catch_response=True) as r:
            if r.status_code >= 500 or r.status_code == 0:
                r.failure(f"{r.status_code}: {r.text[:120]}")
                return gevent.sleep(0.5)  # se conserva `pending`: el reenvío lleva el mismo client_id
            if r.status_code != 200:
                r.failure(f"{r.status_code}: {r.text[:120]}")
                self.pending = self.session_id = None  # rechazada (p. ej. tarjeta ya respondida): se reubica con otra sesión
                return
            try:
                reply = r.json()["session"]
            except (ValueError, KeyError, TypeError):
                r.failure(f"respuesta inesperada: {r.text[:120]}")
                self.pending = self.session_id = None
                return
            r.success()
        self.pending = None
        for added in reply["cards_added"]:  # refuerzos: el servidor los inserta en esa posición
            self.cards.insert(added["position"], added)
        self.position = reply["position"]
        if reply["status"] != "active":
            self.session_id = None


@events.quitting.add_listener
def _verdict(environment, **_):
    if exhausted:
        print(f"[carga] {len(exhausted)} estudiantes se quedaron sin tarjetas nuevas antes de terminar: acorta la prueba, "
              "sube --new-limit de seed.py o usa --reset-progress y vuelve a correr.")
    if not common.verdict(environment, SCENARIO, METHOD, ENDPOINT, P95_LIMIT_MS):
        environment.process_exit_code = 1
