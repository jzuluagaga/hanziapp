"""La prueba de carga `load_dictionary_search` (HU-E07-01 #5) no corre aquí: son 5.400 palabras y mide tiempos.
Estas pruebas solo comprueban que el comando funciona, con pocas palabras y un tope holgado."""
import io
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from content.management.commands.load_dictionary_search import database_allowed, percentile
from content.models import Word

GUARD = "content.management.commands.load_dictionary_search.database_allowed"


class LoadDictionarySearchCommandTests(TestCase):
    def test_load_dictionary_search_guard_and_percentile(self):
        self.assertTrue(database_allowed("/tmp/hanzi.load.dev.sqlite3", True))
        self.assertTrue(database_allowed("/tmp/hanzi-e2e.dev.sqlite3", True))
        self.assertFalse(database_allowed("/tmp/hanzi.load.dev.sqlite3", False))
        self.assertFalse(database_allowed("db.equipo.dev.sqlite3", True))
        with self.assertRaises(CommandError):  # aquí DEBUG=False y la base es en memoria
            call_command("load_dictionary_search", stdout=io.StringIO())
        self.assertEqual(Word.objects.count(), 0)
        self.assertEqual(percentile([5, 1, 3, 2, 4, 10, 9, 8, 7, 6], 95), 10)
        self.assertEqual(percentile([5, 1, 3, 2, 4, 10, 9, 8, 7, 6], 50), 5)

    def test_load_dictionary_search_command_smoke(self):
        out = io.StringIO()
        with mock.patch(GUARD, return_value=True):
            call_command("load_dictionary_search", words=60, requests=12, max_ms=60000, stdout=out)
        self.assertEqual(Word.objects.count(), 60)
        self.assertIn("load_dictionary_search", out.getvalue())
        self.assertIn("Q-06 cumplido", out.getvalue())
        with mock.patch(GUARD, return_value=True):  # segunda corrida: no duplica palabras
            call_command("load_dictionary_search", words=60, requests=4, max_ms=60000, stdout=io.StringIO())
        self.assertEqual(Word.objects.count(), 60)
