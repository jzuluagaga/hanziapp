"""
Métricas del tablero (07-eventos-y-metricas.md §4, HU-E14-01).

Se calculan solo con la tabla de eventos, por cohorte. "Activado" es una cuenta
con al menos una respuesta contada.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from django.db.models import Count

from .models import Event

INTERVAL_BUCKETS = [("1", 1, 1), ("2-6", 2, 6), ("7-20", 7, 20), ("21+", 21, 10**9)]
ACTIVATION_WINDOW = timedelta(hours=24)  # M-01
SKILL_ORDER = ["recognition", "listening", "writing"]
ALL_COHORTS = "(todas)"


def _accounts():
    """{account_key: {"cohort", "registered": date, "active": set[date]}} de las cuentas activadas."""
    accounts: dict = {}
    for e in Event.objects.filter(name="account_registered", account_key__isnull=False).only(
        "account_key", "cohort", "local_day",
    ):
        accounts[e.account_key] = {"cohort": e.cohort or "—", "registered": e.local_day, "active": set()}
    for key, day in Event.objects.filter(
        name="answer_recorded", props__counted=True, account_key__isnull=False,
    ).values_list("account_key", "local_day"):
        if key in accounts and day:
            accounts[key]["active"].add(day)
    return {k: v for k, v in accounts.items() if v["active"] and v["registered"]}


def _by_cohort(rows: dict) -> dict[str, list]:
    """Filas por cohorte, en orden alfabético, y al final el total de todas."""
    grouped = defaultdict(list)
    for a in rows.values():
        grouped[a["cohort"]].append(a)
    out = {cohort: grouped[cohort] for cohort in sorted(grouped)}
    if rows:
        out[ALL_COHORTS] = list(rows.values())
    return out


def _ratio(num: int, den: int) -> dict:
    return {"num": num, "den": den, "pct": round(100 * num / den, 1) if den else None}


def activation_24h() -> dict[str, dict]:
    """
    M-01: cuentas con una respuesta contada en las 24 h siguientes al registro ÷ cuentas registradas.

    A diferencia de las demás, el denominador son todas las cuentas registradas, no solo las
    activadas. La ventana es [registro, registro + 24 h], con el extremo incluido. Solo eventos.
    """
    registered: dict = {}
    for e in Event.objects.filter(name="account_registered", account_key__isnull=False).only(
        "account_key", "cohort", "occurred_at",
    ):
        registered[e.account_key] = {"cohort": e.cohort or "—", "at": e.occurred_at, "activated": False}
    for key, at in Event.objects.filter(
        name="answer_recorded", props__counted=True, account_key__isnull=False,
    ).values_list("account_key", "occurred_at"):
        account = registered.get(key)
        if account and account["at"] <= at <= account["at"] + ACTIVATION_WINDOW:
            account["activated"] = True
    return {
        cohort: _ratio(sum(a["activated"] for a in accounts), len(accounts))
        for cohort, accounts in _by_cohort(registered).items()
    }


def retention_by_day(days=(1, 7, 28)) -> dict[str, dict[int, dict]]:
    """M-03: activados con día activo exactamente el día N desde su registro."""
    result = {}
    for cohort, accounts in _by_cohort(_accounts()).items():
        result[cohort] = {
            n: _ratio(sum(1 for a in accounts if a["registered"] + timedelta(days=n) in a["active"]), len(accounts))
            for n in days
        }
    return result


def week4_retention() -> dict[str, dict]:
    """M-02: activados con algún día activo entre el 22 y el 28 desde su registro."""
    result = {}
    for cohort, accounts in _by_cohort(_accounts()).items():
        hits = 0
        for a in accounts:
            window = {a["registered"] + timedelta(days=n) for n in range(22, 29)}
            hits += bool(window & a["active"])
        result[cohort] = _ratio(hits, len(accounts))
    return result


def accuracy_by_interval() -> dict[str, dict[str, dict]]:
    """M-04: pass ÷ contadas sin refuerzos, por tramo de intervalo programado y habilidad."""
    counts: dict = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    rows = Event.objects.filter(name="answer_recorded", props__counted=True).values_list("props", flat=True)
    for p in rows:
        if p.get("is_reinforcement"):
            continue
        days = p.get("scheduled_days") or 0
        bucket = next((label for label, lo, hi in INTERVAL_BUCKETS if lo <= days <= hi), None)
        if bucket is None:
            continue
        cell = counts[p.get("skill") or "?"][bucket]
        cell[1] += 1
        cell[0] += p.get("grade") == "pass"
    return {skill: {b: _ratio(*buckets[b]) for b, _, _ in INTERVAL_BUCKETS} for skill, buckets in counts.items()}


def sessions_completed() -> dict[str, dict]:
    """M-07: `session_completed` ÷ `session_started`, por habilidad. Solo eventos."""
    counts: dict = defaultdict(lambda: {"session_started": 0, "session_completed": 0})
    rows = (
        Event.objects.filter(name__in=["session_started", "session_completed"])
        .order_by().values("name", "props__skill").annotate(n=Count("pk"))
    )
    for row in rows:
        counts[row["props__skill"] or "?"][row["name"]] += row["n"]
    skills = [s for s in SKILL_ORDER if s in counts] + sorted((s for s in counts if s not in SKILL_ORDER), key=str)
    return {s: _ratio(counts[s]["session_completed"], counts[s]["session_started"]) for s in skills}


def day_mix() -> dict[str, int]:
    """M-14: reparto de días cerrados."""
    out = {"active": 0, "exempt": 0, "missed": 0}
    for status in Event.objects.filter(name="day_closed").values_list("props__status", flat=True):
        if status in out:
            out[status] += 1
    return out


MISS_BUCKETS = ["0", "1", "2", "3", "4+"]


def writing_report() -> dict:
    """M-10: escritura de memoria, solo con eventos `answer_recorded`."""
    rows = Event.objects.filter(
        name="answer_recorded", props__skill="writing", props__mode="recall",
    ).values_list("props", flat=True)
    total = passes = 0
    misses = {label: 0 for label in MISS_BUCKETS}
    hint = {"used": [0, 0], "not_used": [0, 0]}  # [aciertos, respuestas]
    for props in rows:
        total += 1
        passed = props.get("grade") == "pass"
        passes += passed
        value = props.get("stroke_misses") or 0
        label = str(value) if value <= 3 else "4+"
        misses[label] += 1
        cell = hint["used"] if props.get("hint_used") else hint["not_used"]
        cell[0] += passed
        cell[1] += 1
    return {
        "recall": _ratio(passes, total),
        "misses": {
            label: {"count": count, "pct": round(100 * count / total, 1) if total else None}
            for label, count in misses.items()
        },
        "hint": {name: _ratio(*counts) for name, counts in hint.items()},
    }


def summary(today: date | None = None) -> dict:
    return {
        "activation": activation_24h(),
        "retention": retention_by_day(),
        "week4": week4_retention(),
        "accuracy": accuracy_by_interval(),
        "sessions": sessions_completed(),
        "days": day_mix(),
        "writing": writing_report(),
        "buckets": [b for b, _, _ in INTERVAL_BUCKETS],
    }
