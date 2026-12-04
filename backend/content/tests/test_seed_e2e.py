"""Datos de prueba de extremo a extremo (tareas/03). No usa /dev/null: la salida se captura con StringIO."""
import io
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from content.management.commands.seed_e2e import E2E_EMAIL, E2E_PASSWORD, LISTEN_EMAIL, LISTEN_WORDS, database_allowed
from content.models import AudioAsset, LanguageContentVersion, ThirdPartyGloss, VersionStatus, Word
from decks.models import Deck
from scheduling.models import ReviewState

GUARD = "content.management.commands.seed_e2e.database_allowed"


class SeedE2ETests(TestCase):
    def seed(self):
        with mock.patch(GUARD, return_value=True):  # la base de pruebas es en memoria: se salta solo la guardia
            call_command("seed_e2e", stdout=io.StringIO())

    def snapshot(self):
        return {
            "words": Word.objects.count(),
            "published": LanguageContentVersion.objects.filter(status=VersionStatus.PUBLISHED).count(),
            "audio": AudioAsset.objects.count(),
            "decks": Deck.objects.filter(kind=Deck.Kind.SYSTEM).count(),
            "users": get_user_model().objects.count(),
            "review_states": ReviewState.objects.count(),
        }

    def test_seed_e2e_is_idempotent_and_guarded(self):
        # Guardia: DEBUG=True y un nombre que termine en e2e.dev.sqlite3.
        self.assertTrue(database_allowed("/tmp/hanzi-e2e.dev.sqlite3", True))
        self.assertFalse(database_allowed("/tmp/hanzi-e2e.dev.sqlite3", False))
        self.assertFalse(database_allowed("db.equipo.dev.sqlite3", True))
        self.assertFalse(database_allowed("db.sqlite3", True))
        with self.assertRaises(CommandError):  # aquí DEBUG=False y la base es en memoria
            call_command("seed_e2e", stdout=io.StringIO())
        self.assertEqual(Word.objects.count(), 0)

        # Primera ejecución: 40 + 10 palabras ficticias publicadas, audio de marcador, mazos y cuenta.
        self.seed()
        first = self.snapshot()
        self.assertEqual(Word.objects.filter(hsk_level=1).count(), 40)
        self.assertEqual(Word.objects.filter(hsk_level=2).count(), 10)
        self.assertEqual(first["published"], 50)
        self.assertGreater(first["decks"], 0)
        self.assertEqual(ThirdPartyGloss.objects.count(), 0)  # nada de glosas de terceros
        self.assertTrue(AudioAsset.objects.exists())
        self.assertTrue(all(a.file.startswith("tts:") for a in AudioAsset.objects.all()))
        account = get_user_model().objects.get(email=E2E_EMAIL)
        self.assertTrue(account.check_password(E2E_PASSWORD))

        # Cuenta de escucha: lectura aprobada desde ayer en LISTEN_WORDS palabras, sin ningún estado de escucha.
        listen = get_user_model().objects.get(email=LISTEN_EMAIL)
        self.assertEqual(ReviewState.objects.filter(account=listen, skill="recognition").count(), LISTEN_WORDS)
        self.assertEqual(ReviewState.objects.filter(account=listen, skill="listening").count(), 0)

        # Segunda ejecución: no duplica nada.
        self.seed()
        self.assertEqual(self.snapshot(), first)
