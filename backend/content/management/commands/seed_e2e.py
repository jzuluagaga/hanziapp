"""
SOLO PRUEBAS DE EXTREMO A EXTREMO. Crea datos ficticios y reproducibles para
Playwright: 40 palabras de HSK 1 y 10 de HSK 2 publicadas en español (con audio
de marcador `tts:`), los mazos del sistema y la cuenta e2e@example.com.

No usa datos reales ni glosas de terceros. Es repetible: lo que ya existe no se
duplica. Como `dev_publish_sample`, se niega a correr salvo con DEBUG=True y una
base cuyo nombre termine en `e2e.dev.sqlite3`, para que nunca toque la base del
equipo ni la de producción.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone


from content.models import AudioAsset, Example, Word
from content.services.environment import text_hash
from decks.services import build_system_decks
from hanzi_backend.testing import make_level
from scheduling.models import ReviewState
from ops import params
from users.services import local_day, register

E2E_EMAIL = "e2e@example.com"
E2E_PASSWORD = "claveSegura-HanziApp-4821"  # fija a propósito: la base es descartable y ficticia
E2E_VOICE = "e2e-browser-tts"

LISTEN_EMAIL = "e2e-listen@example.com"
LISTEN_WORDS = 30
# (nivel, cuántas palabras, desde qué posición de HANZI): 40 de HSK 1 y 10 de HSK 2.
PLAN = [(1, 40, 0), (2, 10, 40)]
DB_SUFFIX = "e2e.dev.sqlite3"


def database_allowed(name: str, debug: bool) -> bool:
    """La guardia: solo con DEBUG=True y una base *e2e.dev.sqlite3."""
    return bool(debug) and str(name).endswith(DB_SUFFIX)


class Command(BaseCommand):
    help = "SOLO PRUEBAS E2E: crea palabras ficticias publicadas, mazos y la cuenta e2e@example.com."

    @transaction.atomic
    def handle(self, *args, **opts):
        name = str(settings.DATABASES["default"].get("NAME", ""))
        if not database_allowed(name, settings.DEBUG):
            raise CommandError(f"Solo con DEBUG=True y DATABASE_URL apuntando a un archivo *{DB_SUFFIX}.")

        created = 0
        for level, count, start in PLAN:
            if Word.objects.filter(hsk_level=level).exists():
                continue  # ya sembrado: no se duplica
            # audio=False: el audio de marcador se crea abajo, con `tts:` y su propia voz.
            created += len(make_level(level, count, start=start, audio=False))

        levels = [level for level, _, _ in PLAN]
        texts = set(Word.objects.filter(hsk_level__in=levels).values_list("hanzi", flat=True))
        texts |= set(Example.objects.filter(sense__base_version__word__hsk_level__in=levels)
                     .values_list("text_zh", flat=True))
        for text in texts:
            AudioAsset.objects.get_or_create(
                text_hash=text_hash(text), spoken_language="zh", voice=E2E_VOICE,
                defaults={"text": text, "file": f"tts:{text}"},
            )

        build_system_decks()

        user_model = get_user_model()
        account = "ya existía"
        if not user_model.objects.filter(email__iexact=E2E_EMAIL).exists():
            register(name="E2E", email=E2E_EMAIL, password=E2E_PASSWORD,
                     policy_version=params.value("data_policy_version"), is_adult=True, tz="America/Bogota")
            account = "creada"
        self.seed_listening_account()
        self.stdout.write(self.style.WARNING(
            f"[E2E] {created} palabras nuevas, {len(texts)} textos con audio de marcador, "
            f"cuenta {E2E_EMAIL} {account} en {name}"
        ))

    def seed_listening_account(self):
        user_model = get_user_model()
        if not user_model.objects.filter(email__iexact=LISTEN_EMAIL).exists():
            register(name="E2E escucha", email=LISTEN_EMAIL, password=E2E_PASSWORD,
                     policy_version=params.value("data_policy_version"), is_adult=True, tz="America/Bogota")
        account = user_model.objects.get(email__iexact=LISTEN_EMAIL)
        now = timezone.now()
        today = local_day(account, now)
        yesterday = today - timedelta(days=1)
        for word in Word.objects.filter(hsk_level=1).order_by("syllabus_order")[:LISTEN_WORDS]:
            ReviewState.objects.get_or_create(
                account=account, skill="recognition", unit_key=str(word.pk),
                defaults=dict(word=word, stability=5.0, difficulty=5.0, fsrs_state=2,
                              due_at=now + timedelta(days=7), due_day=today + timedelta(days=7),
                              last_review_at=now - timedelta(days=1), last_review_day=yesterday,
                              reps=1, first_pass_day=yesterday),
            )
