# Pruebas de carga (Locust)

Miden dos requisitos de `Docs/06-calidad.md` contra un servidor local, con **datos ficticios** (nunca datos reales de estudiantes):

| Escenario | Requisito | Qué hace | Umbral |
|---|---|---|---|
| `load_answer_submit` (`load_answer_submit.py`) | Q-01 | 50 estudiantes, cada uno con su cuenta, inician una sesión de lectura y responden con ritmo humano, una respuesta cada 3 s (D-50, propuesta) | p95 de `POST /api/v1/answers` ≤ 300 ms |
| `load_dictionary_search` (`load_dictionary_search.py`) | Q-06 | Estudiantes buscan por hanzi, pinyin y significado con las 5.400 palabras cargadas | p95 de `GET /api/v1/words/search` ≤ 300 ms |

Todo vive en esta carpeta. No toca `requirements.txt` ni el núcleo de la aplicación.

## 1. Instalar Locust (una vez)

Locust va en un entorno propio, para no mezclarlo con las dependencias de la aplicación:

```bash
cd backend
python3.12 -m venv load/.venv
load/.venv/bin/pip install locust        # probado con locust 2.47.0
```

## 2. Crear la base de carga y las cuentas

`seed.py` llena una base con las **5.400 palabras ficticias** publicadas en español (300, 200, 500, 1.000, 1.600 y 1.800 por nivel), sus mazos del sistema y **50 cuentas de estudiante** (`estudiante001@carga.example` … `estudiante050@carga.example`, contraseña `clave-de-carga-123`, solo para bases locales de carga). Cada cuenta tiene 500 tarjetas nuevas al día —todo HSK 1 y 2, lo que cubre el plan Free— para poder responder sin parar. Se niega a correr si el nombre de la base no contiene `load`, así que no puede tocar `db.equipo.dev.sqlite3` ni producción.

**PostgreSQL en Docker** (la que cuenta: es la de producción, D-32):

```bash
docker run -d --name hanzi-load-pg -e POSTGRES_USER=carga -e POSTGRES_PASSWORD=carga \
  -e POSTGRES_DB=hanzi_load -p 127.0.0.1:54329:5432 postgres:16
export DATABASE_URL=postgres://carga:carga@127.0.0.1:54329/hanzi_load
```

**SQLite** (más rápido de montar, pero ver los límites en la sección 6):

```bash
export DATABASE_URL=sqlite:///$PWD/load/load.sqlite3      # desde backend/
```

Luego, con cualquiera de las dos:

```bash
.venv/bin/python manage.py migrate
.venv/bin/python load/seed.py                     # 5.400 palabras, mazos y 50 cuentas (unos 10 s)
.venv/bin/python load/seed.py --reset-progress    # antes de repetir: deja las cuentas sin progreso
.venv/bin/python load/seed.py --wipe              # borra todo y vuelve a cargar
```

## 3. Arrancar el servidor

```bash
DEBUG=False SECURE_SSL_REDIRECT=False AUTH_THROTTLE_RATE=10000/min \
  .venv/bin/python manage.py runserver 8000 --noreload > /tmp/hanzi-load-server.log 2>&1 &
```

- `DEBUG=False`: con `True`, Django guarda cada consulta en memoria y falsea la medición.
- `SECURE_SSL_REDIRECT=False`: sin esto redirige todo a HTTPS.
- `AUTH_THROTTLE_RATE=10000/min`: el límite real (30 por minuto y dirección, Q-12) bloquearía los 50 inicios de sesión desde un solo equipo. Solo para la prueba.

## 4. Correr los escenarios

Desde `backend/`:

```bash
load/.venv/bin/locust -f load/load_answer_submit.py --headless -u 50 -r 5 -t 90s --reset-stats --host http://127.0.0.1:8000
load/.venv/bin/locust -f load/load_dictionary_search.py --headless -u 20 -r 5 -t 75s --reset-stats --host http://127.0.0.1:8000
```

`-u` son los estudiantes, `-r` cuántos entran por segundo, `-t` la duración. `--reset-stats` borra las estadísticas cuando entran todos, para que los inicios de sesión no cuenten. Sin `--headless` se abre la interfaz en <http://localhost:8089>. `--csv load/results/nombre` guarda los números (la carpeta no se sube).

Variables opcionales: `LOAD_HOST`, `LOAD_ACCOUNTS` (50), `LOAD_MIN_REQUESTS` (300); en respuestas, `THINK_TIME` (segundos entre respuestas; 3 por defecto según D-50; 0 = sin parar) y `FAIL_RATE` (proporción de «No recordé», 0,15); en búsqueda, `SEARCH_WAIT_MIN` y `SEARCH_WAIT_MAX`.

## 5. Leer el resultado

Al terminar, el escenario imprime un bloque como este y sale con código 0 si cumple y 1 si no:

```
load_answer_submit: POST /api/v1/answers
  peticiones 1301 · errores 0 · mediana 73 ms · p95 120 ms · máximo 176 ms · 16.1 peticiones/s
  umbral: p95 ≤ 300 ms  →  CUMPLE
```

- **p95** es el tiempo que no superan el 95 % de las peticiones. En la tabla de Locust es la columna `95%`.
- Un escenario **no cumple** si el p95 supera el umbral, si hubo más de 1 % de errores, o si hizo menos de `LOAD_MIN_REQUESTS` peticiones. Las dos últimas condiciones existen porque una prueba que falla rápido o dura poco daría un p95 bonito y falso. Debajo del veredicto salen las otras rutas con errores.
- **Q-01 se mide con `THINK_TIME=3` (D-50, propuesta).** Respuestas sin parar (`THINK_TIME=0`) es una prueba de capacidad aparte: con todos los estudiantes siempre esperando una respuesta, la latencia sale ≈ estudiantes ÷ respuestas por segundo que aguanta el servidor (ley de Little). No dice lo rápida que es la ruta, sino cuántas respuestas por segundo caben.- Si salen estudiantes «sin tarjetas nuevas», la prueba es demasiado larga para las 500 de cada cuenta: acórtala o usa `--reset-progress`.
- Corre Locust en **un solo proceso** (sin `--processes` ni workers): el reparto de cuentas es por proceso y, con varios, dos estudiantes compartirían cuenta.
- La credencial dura 15 minutos: las pruebas deben ser más cortas.

### Medición de referencia (28 nov 2026)

MacBook Air de 10 núcleos, PostgreSQL 16 en Docker Desktop y `runserver` de un solo proceso, con Locust en la misma máquina. Sirve para comparar entre cortes, no como cifra de producción.

| Escenario | Base | p95 | Peticiones/s | Errores | Umbral 300 ms |
|---|---|---|---|---|---|
| Respuestas, 50 estudiantes, sin parar | PostgreSQL | 610 ms | 148 | 0 | No cumple |
| Respuestas, 50 estudiantes, sin parar, gunicorn con 4 procesos | PostgreSQL | 330 ms | 185 | 0 | No cumple |
| Respuestas, 50 estudiantes, `THINK_TIME=3` | PostgreSQL | 120 ms | 16 | 0 | Cumple |
| Búsqueda, 20 estudiantes | PostgreSQL | 110 ms | 15 | 0 | Cumple |
| Búsqueda, 50 estudiantes | PostgreSQL | 250 ms | 37 | 0 | Cumple |
| Respuestas, 50 estudiantes, sin parar | SQLite | 19 ms | 174 | 16 % de 500 | No cumple |
| Respuestas, 50 estudiantes, `THINK_TIME=3` | SQLite | 40 ms | 12 | 32 % de 500 | No cumple |
| Búsqueda, 20 estudiantes | SQLite | 830 ms | 14 | 0 | No cumple |

## 6. Si no se cumple: ubicar la ruta lenta

No se optimiza el núcleo para que una prueba pase: se reporta qué ruta es lenta y con qué consulta. `profile_queries.py` hace una petición cada vez, con JWT real y sin concurrencia, y muestra por ruta cuántas consultas hace, cuánto tarda en la base y cuánto en Python, y las consultas que más pesan (con `connection.queries`, sin instalar nada):

```bash
.venv/bin/python load/profile_queries.py --repeat 20
```

Con la base de referencia, PostgreSQL: `POST /answers` tarda 19 ms con 28 consultas (5 ms en la base) y 24 ms con 49 cuando es «No recordé» (25 son `UPDATE study_sessioncard SET position = position + 1` uno por tarjeta, en `study/services.py`); `POST /sessions`, 46 ms con 38 consultas; `GET /words/search` por pinyin o significado, 31–33 ms, de los que unos 23 son Python recorriendo las 5.400 palabras y sus significados en cada petición (`content/services/reading.py`, `search`); por hanzi, 7 ms.

## 7. Límites de la medición

- **`runserver` no es el servidor de producción.** Es de un solo proceso (el GIL limita el caudal); el repositorio no fija cómo se despliega. Las cifras son un punto de partida, como dice `06-calidad.md`.
- **SQLite no sirve para medir concurrencia.** Con escrituras simultáneas responde 500 (`database is locked`) y la búsqueda, que escribe un evento por consulta, se serializa. Úsala solo para comprobar que los escenarios corren.
- **Docker, Locust y el servidor comparten máquina**, y la red es el bucle local: no incluye el salto entre Vercel y Railway (`09-arquitectura.md` §8).
- Los datos son ficticios: imitan la forma (cantidad por nivel, longitud, acepciones, ejemplos, pinyin con tonos), no el contenido.
