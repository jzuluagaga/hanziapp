"""Piezas comunes de los escenarios de carga: cuentas, inicio de sesión y veredicto contra el umbral."""
from __future__ import annotations

import itertools
import os

import fakedata

HOST = os.getenv("LOAD_HOST", "http://127.0.0.1:8000")
ACCOUNTS = int(os.getenv("LOAD_ACCOUNTS", "50"))  # cuentas creadas con seed.py

_next_account = itertools.count(1)


def claim_account() -> int | None:
    """Cada estudiante virtual usa su propia cuenta. El contador es del proceso: corre Locust en un solo proceso
    (sin --processes ni workers), o varios estudiantes compartirían cuenta y se cerrarían las sesiones. Devuelve None si ya no quedan: ese estudiante no hace nada
    (no se detiene: Locust lo reemplazaría por otro y se perdería la cuenta del siguiente)."""
    index = next(_next_account)
    if index > ACCOUNTS:
        print(f"[carga] no hay cuenta {index}: crea más con `seed.py --accounts N` o baja el número de usuarios (-u).")
        return None
    return index


def login(user, index: int) -> bool:
    """Inicia sesión con la ruta real y deja la credencial en las cabeceras del cliente. False si no pudo."""
    with user.client.post(
        "/api/v1/auth/login", json={"email": fakedata.account_email(index), "password": fakedata.PASSWORD},
        name="/api/v1/auth/login", catch_response=True,
    ) as r:
        token = None
        if r.status_code == 200:
            try:
                token = r.json().get("access")
            except ValueError:
                pass
        if not token:
            r.failure(f"no se pudo iniciar sesión ({r.status_code}): {r.text[:120]}")
            print("[carga] el inicio de sesión falló; si es 429, arranca el servidor con AUTH_THROTTLE_RATE=10000/min (README).")
            return False
        r.success()
    user.client.headers["Authorization"] = f"Bearer {token}"
    return True


def verdict(environment, scenario: str, method: str, name: str, limit_ms: int, *,
            min_requests: int = int(os.getenv("LOAD_MIN_REQUESTS", "300")), max_fail_ratio: float = 0.01) -> bool:
    """Imprime el resultado del escenario y dice si cumple. Una prueba que casi no hizo peticiones o que falló casi
    siempre no vale: un error rápido da un p95 bonito y falso."""
    entry = environment.stats.get(name, method)
    n = entry.num_requests
    p95 = entry.get_response_time_percentile(0.95) if n else None
    problems = []
    if n < min_requests:
        problems.append(f"solo {n} peticiones (mínimo {min_requests}): prueba demasiado corta o sin tarjetas")
    if entry.fail_ratio > max_fail_ratio:
        problems.append(f"{entry.fail_ratio:.1%} de errores (máximo {max_fail_ratio:.0%})")
    if p95 is not None and p95 > limit_ms:
        problems.append(f"p95 de {p95:.0f} ms supera el umbral de {limit_ms} ms")
    ok = not problems
    others = [(e.method, e.name, e.num_failures, e.num_requests) for e in environment.stats.entries.values()
              if e.num_failures and (e.method, e.name) != (method, name)]
    print("\n" + "=" * 78)
    print(f"{scenario}: {method} {name}")
    print(f"  peticiones {n} · errores {entry.num_failures} · mediana {entry.median_response_time} ms · "
          f"p95 {'—' if p95 is None else f'{p95:.0f} ms'} · máximo {entry.max_response_time:.0f} ms · "
          f"{entry.total_rps:.1f} peticiones/s")
    print(f"  umbral: p95 ≤ {limit_ms} ms  →  {'CUMPLE' if ok else 'NO CUMPLE'}")
    for problem in problems:
        print(f"  - {problem}")
    for m, n_, failed, total in others:  # no deciden el veredicto, pero un fallo en otra ruta también cuenta como dato
        print(f"  (otra ruta con errores: {m} {n_}: {failed} de {total})")
    print("=" * 78)
    return ok
