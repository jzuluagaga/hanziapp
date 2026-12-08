"""Pruebas de HU-E00-02, HU-E14-01 y eventos del navegador."""
import re
import uuid
from datetime import date, datetime, timedelta, timezone as tz

from django.contrib.auth.models import Permission
from django.db import transaction
from django.test import SimpleTestCase, TestCase

from analytics import charts
from analytics.metrics import (
    accuracy_by_interval, activation_24h, retention_by_day, sessions_completed, summary, week4_retention,
    writing_report,
)
from analytics.models import AccountKey, Event
from analytics.schemas import FORBIDDEN_FIELDS, SCHEMAS
from analytics.services import EventSchemaError, emit
from hanzi_backend.testing import TEST_YEAR, client_for, student
from ops import params
from ops.models import Parameter


class E00Analytics(TestCase):
    def setUp(self):
        self.user = student(cohort="clase-a")

    def test_e00_02_events_carry_common_fields(self):
        e = client_for(self.user).post("/api/v1/events", {"name": "audio_played", "props": {"context": "card", "target": "word"}},
                                       format="json", HTTP_X_CLIENT="mobile_web", HTTP_X_APP_VERSION="1.2.3")
        self.assertEqual(e.status_code, 202)
        ev = Event.objects.get(name="audio_played")
        self.assertEqual((ev.cohort, ev.ui_language, ev.study_language, ev.plan, ev.client, ev.app_version),
                         ("clase-a", "es", "es", "free", "mobile_web", "1.2.3"))
        self.assertIsNotNone(ev.local_day)
        self.assertEqual(ev.account_key, AccountKey.objects.get(account=self.user).key)

    def test_event_schemas_have_no_pii(self):
        for name, fields in SCHEMAS.items():
            self.assertFalse(fields & FORBIDDEN_FIELDS, name)
        with self.assertRaises(EventSchemaError):
            emit("search_performed", self.user, query_kind="meaning", result_count=1, query="secreto")
        with self.assertRaises(EventSchemaError):
            emit("evento_inventado", self.user)

    def test_e00_02_event_rolls_back_with_fact(self):
        try:
            with transaction.atomic():
                emit("progress_viewed", self.user)
                raise RuntimeError("el hecho falla")
        except RuntimeError:
            pass
        self.assertFalse(Event.objects.filter(name="progress_viewed").exists())

    def test_e00_02_account_key_is_pseudonymous(self):
        emit("progress_viewed", self.user)
        key = str(AccountKey.objects.get(account=self.user).key)
        self.assertNotEqual(key, str(self.user.pk))
        self.assertNotIn(self.user.email.split("@")[0], key)
        other = student("beto@example.com")
        emit("progress_viewed", other)
        self.assertNotEqual(key, str(AccountKey.objects.get(account=other).key))

    def test_e00_02_client_events_whitelist(self):
        c = client_for(self.user)
        self.assertEqual(c.post("/api/v1/events", {"name": "session_completed", "props": {}}, format="json").json()["error"],
                         "event_not_allowed")
        self.assertEqual(c.post("/api/v1/events", {"name": "audio_played", "props": {"comment": "x"}}, format="json").status_code, 400)

    def test_e05_03_hint_event_schema(self):
        c = client_for(self.user)
        self.assertEqual(c.post("/api/v1/events", {"name": "writing_hint_shown", "props": {"auto": True}}, format="json").status_code, 202)
        self.assertEqual(Event.objects.get(name="writing_hint_shown").props, {"auto": True})
        self.assertEqual(c.post("/api/v1/events", {"name": "writing_hint_shown", "props": {"char": "我"}}, format="json").status_code, 400)

    def test_e07_03_stroke_event_accepted(self):
        r = client_for(self.user).post("/api/v1/events", {"name": "stroke_order_played"}, format="json")
        self.assertEqual(r.status_code, 202)
        self.assertTrue(Event.objects.filter(name="stroke_order_played").exists())


class E14Dashboard(TestCase):
    """Métricas calculadas solo con eventos, como en producción."""

    def _account(self, key_day: date, active_offsets, cohort="a"):
        import uuid

        key = uuid.uuid4()
        Event.objects.create(name="account_registered", occurred_at=datetime.now(tz.utc), account_key=key, cohort=cohort,
                             local_day=key_day, props={"has_cohort": True})
        for off in active_offsets:
            Event.objects.create(name="answer_recorded", occurred_at=datetime.now(tz.utc), account_key=key, cohort=cohort,
                                 local_day=key_day + timedelta(days=off), props={"counted": True, "skill": "recognition"})
        return key

    def test_e14_01_retention_by_day(self):
        d = date(TEST_YEAR, 12, 1)
        self._account(d, [0, 1, 7])
        self._account(d, [0, 28])
        self._account(d, [])  # nunca se activó: no cuenta
        r = retention_by_day()["a"]
        self.assertEqual((r[1]["num"], r[7]["num"], r[28]["num"], r[1]["den"]), (1, 1, 1, 2))

    def test_e14_01_week4_retention(self):
        d = date(TEST_YEAR, 12, 1)
        self._account(d, [0, 22])
        self._account(d, [0, 29])
        self._account(d, [0], cohort="b")
        w = week4_retention()
        self.assertEqual(w["a"]["pct"], 50.0)
        self.assertEqual(w["b"]["pct"], 0.0)
        self.assertEqual(w["(todas)"]["den"], 3)

    def test_e14_01_accuracy_by_interval(self):
        base = {"counted": True, "skill": "recognition", "is_reinforcement": False}
        rows = [(1, "pass"), (1, "fail"), (3, "pass"), (30, "pass"), (0, "pass")]
        for days, grade in rows:
            Event.objects.create(name="answer_recorded", occurred_at=datetime.now(tz.utc), props={**base, "scheduled_days": days, "grade": grade})
        Event.objects.create(name="answer_recorded", occurred_at=datetime.now(tz.utc),
                             props={**base, "scheduled_days": 1, "grade": "fail", "is_reinforcement": True})
        acc = accuracy_by_interval()["recognition"]
        self.assertEqual((acc["1"]["num"], acc["1"]["den"]), (1, 2))
        self.assertEqual((acc["2-6"]["pct"], acc["21+"]["pct"], acc["7-20"]["den"]), (100.0, 100.0, 0))

    def test_m10_writing_report(self):
        rows = [
            {"grade": "pass", "stroke_misses": 0, "hint_used": False},
            {"grade": "pass", "stroke_misses": 1, "hint_used": False},
            {"grade": "fail", "stroke_misses": 3, "hint_used": False},
            {"grade": "fail", "stroke_misses": 5, "hint_used": True},
            {"grade": "fail", "stroke_misses": 0, "hint_used": True},
        ]
        for props in rows:
            Event.objects.create(name="answer_recorded", occurred_at=datetime.now(tz.utc),
                                 props={"skill": "writing", "mode": "recall", **props})
        # No cuentan: práctica con guía ni otras habilidades.
        Event.objects.create(name="answer_recorded", occurred_at=datetime.now(tz.utc),
                             props={"skill": "writing", "mode": "guided", "grade": "pass",
                                    "stroke_misses": 0, "hint_used": False})
        Event.objects.create(name="answer_recorded", occurred_at=datetime.now(tz.utc),
                             props={"skill": "recognition", "grade": "pass"})

        r = writing_report()

        self.assertEqual((r["recall"]["num"], r["recall"]["den"], r["recall"]["pct"]), (2, 5, 40.0))
        self.assertEqual({label: cell["count"] for label, cell in r["misses"].items()},
                         {"0": 2, "1": 1, "2": 0, "3": 1, "4+": 1})
        self.assertEqual((r["hint"]["used"]["num"], r["hint"]["used"]["den"], r["hint"]["used"]["pct"]),
                         (0, 2, 0.0))
        self.assertEqual((r["hint"]["not_used"]["num"], r["hint"]["not_used"]["den"],
                          r["hint"]["not_used"]["pct"]), (2, 3, 66.7))
        self.assertEqual(summary()["writing"]["recall"]["den"], 5)

    def test_dashboard_survives_answers_without_skill(self):
        # Un evento con skill nulo y otro sin la clave no deben tumbar el gráfico M-04.
        now = datetime.now(tz.utc)
        base = {"counted": True, "is_reinforcement": False, "scheduled_days": 1, "grade": "pass"}
        Event.objects.create(name="answer_recorded", occurred_at=now, props={**base, "skill": None})
        Event.objects.create(name="answer_recorded", occurred_at=now, props=base)
        self.assertEqual(set(accuracy_by_interval()), {"?"})
        user = student()
        user.is_staff = True
        user.save()
        user.user_permissions.add(Permission.objects.get(codename="view_dashboard"))
        self.client.force_login(user)
        self.assertEqual(self.client.get("/admin/analytics/").status_code, 200)

    def test_e14_01_dashboard_staff_only(self):
        user = student()
        self.client.force_login(user)
        self.assertNotEqual(self.client.get("/admin/analytics/").status_code, 200)
        user.is_staff = True
        user.save()
        self.assertEqual(self.client.get("/admin/analytics/").status_code, 403)
        user.user_permissions.add(Permission.objects.get(codename="view_dashboard"))
        self.assertEqual(self.client.get("/admin/analytics/").status_code, 200)

    def test_m01_activation_24h(self):
        # M-01: respuesta contada en las 24 h siguientes al registro ÷ cuentas registradas.
        t0 = datetime(TEST_YEAR, 12, 1, 10, 0, tzinfo=tz.utc)
        self.assertEqual(activation_24h(), {})

        def account(cohort, *answers_at, counted=True):
            key = uuid.uuid4()
            Event.objects.create(name="account_registered", occurred_at=t0, account_key=key, cohort=cohort,
                                 local_day=t0.date(), props={"has_cohort": True})
            for delta in answers_at:
                Event.objects.create(name="answer_recorded", occurred_at=t0 + delta, account_key=key, cohort=cohort,
                                     local_day=(t0 + delta).date(), props={"counted": counted, "skill": "recognition"})

        account("a", timedelta(hours=23, minutes=59))   # dentro de las 24 h
        account("a", timedelta(hours=24))                # justo a las 24 h: entra
        account("a", timedelta(hours=24, seconds=1))     # un segundo tarde
        account("b", timedelta(hours=1), counted=False)  # respuesta no contada (p. ej. repaso libre)
        account("b")                                     # nunca respondió, pero cuenta en el denominador
        account("b", timedelta(hours=-1))                # respuesta anterior al registro
        Event.objects.create(name="answer_recorded", occurred_at=t0, account_key=uuid.uuid4(),
                             cohort="a", props={"counted": True})  # de una cuenta sin registro: se ignora

        with self.assertNumQueries(2):  # solo eventos, nunca las tablas de cuentas
            m = activation_24h()
        self.assertEqual(list(m), ["a", "b", "(todas)"])
        self.assertEqual((m["a"]["num"], m["a"]["den"], m["a"]["pct"]), (2, 3, 66.7))
        self.assertEqual((m["b"]["num"], m["b"]["den"], m["b"]["pct"]), (0, 3, 0.0))
        self.assertEqual((m["(todas)"]["num"], m["(todas)"]["den"], m["(todas)"]["pct"]), (2, 6, 33.3))

    def test_m07_sessions_completed(self):
        # M-07: session_completed ÷ session_started, por habilidad.
        self.assertEqual(sessions_completed(), {})
        for skill, started, completed in [("writing", 1, 1), ("recognition", 4, 3), ("listening", 2, 0)]:
            for _ in range(started):
                Event.objects.create(name="session_started", occurred_at=datetime.now(tz.utc), props={"skill": skill, "kind": "scheduled"})
            for _ in range(completed):
                Event.objects.create(name="session_completed", occurred_at=datetime.now(tz.utc), props={"skill": skill})
        Event.objects.create(name="session_discarded", occurred_at=datetime.now(tz.utc), props={"skill": "recognition"})

        with self.assertNumQueries(1):
            m = sessions_completed()
        self.assertEqual(list(m), ["recognition", "listening", "writing"])
        self.assertEqual([(m[s]["num"], m[s]["den"], m[s]["pct"]) for s in m],
                         [(3, 4, 75.0), (0, 2, 0.0), (1, 1, 100.0)])

    def test_e14_01_dashboard_draws_svg_and_loads_nothing_from_outside(self):
        d = date(TEST_YEAR, 12, 1)
        self._account(d, [0, 22], cohort="clase-a")
        self._account(d, [0], cohort="clase-b")
        for days, grade in [(1, "pass"), (3, "fail"), (30, "pass")]:
            Event.objects.create(name="answer_recorded", occurred_at=datetime.now(tz.utc),
                                 props={"counted": True, "skill": "listening", "is_reinforcement": False,
                                        "scheduled_days": days, "grade": grade})
        Event.objects.create(name="session_started", occurred_at=datetime.now(tz.utc), props={"skill": "writing"})
        Parameter.objects.update_or_create(key="fsrs_target_retention", defaults={"value": 0.85})
        params.forget("fsrs_target_retention")
        self.addCleanup(params.forget, "fsrs_target_retention")

        owner = student()
        owner.is_staff = True
        owner.save()
        owner.user_permissions.add(Permission.objects.get(codename="view_dashboard"))
        self.client.force_login(owner)
        html = self.client.get("/admin/analytics/").content.decode()

        self.assertEqual(html.count('class="ch-svg"'), 3)  # M-02, M-03 y M-04
        for text in ("✓ 35 %: seguir", "✗ 15 %: parar", "Objetivo 85 %", "clase-a", "M-07 · Sesiones completadas"):
            self.assertIn(text, html)
        # Nada se carga de fuera (D-41): solo rutas del propio servidor, sin CDN.
        self.assertEqual(re.findall(r'(?:src|href|action)="(?:https?:)?//[^"]*"', html), [])
        self.assertEqual(re.findall(r"url\(\s*['\"]?(?:https?:)?//", html), [])
        self.assertTrue(all(s.startswith("/") for s in re.findall(r'<script[^>]*\ssrc="([^"]+)"', html)))


class ChartTests(SimpleTestCase):
    def test_e14_01_chart_escapes_cohort_names(self):
        # El nombre de la cohorte llega en un enlace de registro: nunca debe poder inyectar marcado.
        evil = '<img src=x onerror=alert(1)>"'
        svg = charts.week4_chart({evil: {"num": 1, "den": 4, "pct": 25.0}})
        self.assertNotIn("<img", svg)
        self.assertIn("&lt;img", svg)
        self.assertEqual(svg.count("<svg"), 1)

    def test_e14_01_chart_without_data_draws_nothing(self):
        self.assertEqual(charts.week4_chart({}), "")
        self.assertEqual(charts.retention_chart({}), "")
        self.assertEqual(charts.accuracy_chart({}, ["1", "2-6", "7-20", "21+"], 90), "")

    def test_e14_01_chart_bars_follow_values(self):
        svg = charts.week4_chart({"a": {"num": 0, "den": 4, "pct": 0.0}, "b": {"num": 4, "den": 4, "pct": 100.0}})
        self.assertEqual(svg.count('class="bar f-one"'), 1)  # un 0 % no dibuja barra; la tabla y la ayuda sí lo dicen
        self.assertIn("0 % (0 de 4)", svg)
        self.assertIn("100 % (4 de 4)", svg)
