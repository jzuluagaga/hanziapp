"""HU-E13-02 #5: sintetizar dos veces el mismo texto con su voz guarda un solo audio."""
import unittest

from django.test import TestCase


class SynthesisTests(TestCase):
    # No existe todavía ningún servicio de síntesis en el backend (`content/services/` no tiene uno y
    # `AudioAsset` solo lo escriben los comandos de desarrollo y `seed_e2e`). Sin esa función no hay
    # nada que llamar dos veces y escribir una prueba inventando su nombre o firma sería adivinar.
    # Se deja saltada, con el nombre exacto de la historia, hasta que exista el servicio
    # (p. ej. `content.services.synthesis.synthesize(text, voice)`); entonces: llamarlo dos veces y
    # comprobar `AudioAsset.objects.filter(text_hash=..., voice=...).count() == 1` y una sola llamada
    # al proveedor (mock).
    @unittest.skip("Sin servicio de síntesis en el backend: pendiente de HU-E13-02 #5")
    def test_e13_02_synthesize_audio_is_idempotent(self):
        self.fail("pendiente")
