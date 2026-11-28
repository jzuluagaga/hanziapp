"""
Datos FICTICIOS para las pruebas de carga (Q-01, Q-06). Python puro, sin Django: lo usan
`seed.py` (para llenar la base) y los escenarios de Locust (para elegir qué buscar).

Nada de esto es contenido real ni de estudiantes: los caracteres salen al azar del bloque CJK,
el pinyin son sílabas combinadas al azar y los significados, frases en español armadas con una
lista corta de palabras. Lo único que imita a la realidad es la forma: cuántas palabras hay
por nivel, su longitud, que tengan 1 o 2 acepciones, 3 ejemplos por acepción y pinyin con tonos.

Es determinista: con la misma semilla salen siempre las mismas 5.400 palabras.
"""
from __future__ import annotations

import random
import unicodedata

SEED = 20261128
# Palabras por nivel; acumuladas dan 300, 500, 1.000, 2.000, 3.600 y 5.400 (08-contenido.md §9).
WORDS_PER_LEVEL = [300, 200, 500, 1000, 1600, 1800]
TOTAL_WORDS = sum(WORDS_PER_LEVEL)

# Cuentas de carga: correos del dominio reservado `example`, que nunca existe de verdad.
PASSWORD = "clave-de-carga-123"  # solo para bases locales de carga
COHORT = "carga"


def account_email(index: int) -> str:
    return f"estudiante{index:03d}@carga.example"


def account_name(index: int) -> str:
    return f"Estudiante {index:03d}"


INITIALS = ["b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h", "j", "q", "x", "zh", "ch", "sh", "r", "z", "c", "s", ""]
FINALS = ["a", "o", "e", "i", "u", "ü", "ai", "ei", "ao", "ou", "an", "en", "ang", "eng", "ong", "ia", "ie", "iao", "iu",
          "ian", "in", "iang", "ing", "ua", "uo", "uai", "ui", "uan", "un", "uang", "üe"]
_TONES = {"a": "āáǎà", "e": "ēéěè", "i": "īíǐì", "o": "ōóǒò", "u": "ūúǔù", "ü": "ǖǘǚǜ"}

NOUNS = ["casa", "agua", "libro", "escuela", "amigo", "familia", "ciudad", "comida", "trabajo", "tiempo", "camino",
         "puerta", "mesa", "cielo", "montaña", "río", "carta", "dinero", "música", "idioma", "médico", "estación",
         "ventana", "jardín", "cocina", "mercado", "pregunta", "noticia", "regalo", "viaje", "hermano", "vecino"]
VERBS = ["beber", "comer", "ir", "venir", "leer", "escribir", "hablar", "escuchar", "comprar", "vender", "abrir", "cerrar",
         "esperar", "buscar", "encontrar", "aprender", "enseñar", "caminar", "correr", "dormir", "cantar", "mirar",
         "llamar", "preguntar", "responder", "pensar", "recordar", "olvidar"]
ADJECTIVES = ["grande", "pequeño", "rápido", "lento", "nuevo", "viejo", "bonito", "difícil", "fácil", "caliente", "frío",
              "cercano", "lejano", "limpio", "ruidoso", "tranquilo", "joven", "largo", "corto", "barato", "caro"]
ADVERBS = ["muy", "poco", "siempre", "nunca", "ahora", "después", "aquí", "allí"]
POS = {"noun": 0.5, "verb": 0.3, "adjective": 0.15, "adverb": 0.05}


def _mark(final: str, tone: int) -> str:
    if tone == 5:
        return final
    for v in ("a", "e"):
        if v in final:
            return final.replace(v, _TONES[v][tone - 1], 1)
    if "ou" in final:
        return final.replace("o", _TONES["o"][tone - 1], 1)
    for i in range(len(final) - 1, -1, -1):
        if final[i] in _TONES:
            return final[:i] + _TONES[final[i]][tone - 1] + final[i + 1:]
    return final


def _syllable(rnd: random.Random) -> str:
    return rnd.choice(INITIALS) + _mark(rnd.choice(FINALS), rnd.choice([1, 2, 3, 4, 4, 5]))


def _meaning(rnd: random.Random, pos: str) -> str:
    if pos == "noun":
        text = rnd.choice(NOUNS) + (" " + rnd.choice(ADJECTIVES) if rnd.random() < 0.3 else "")
    elif pos == "verb":
        text = rnd.choice(VERBS) + (" " + rnd.choice(NOUNS) if rnd.random() < 0.25 else "")
    elif pos == "adjective":
        text = (rnd.choice(ADVERBS) + " " if rnd.random() < 0.2 else "") + rnd.choice(ADJECTIVES)
    else:
        text = rnd.choice(ADVERBS)
    if rnd.random() < 0.3:  # sinónimo, como "casa; hogar": la búsqueda separa por ; , ( )
        text += "; " + rnd.choice(NOUNS if pos == "noun" else VERBS if pos == "verb" else ADJECTIVES)
    return text


def build_words(seed: int = SEED, per_level: list[int] | None = None) -> list[dict]:
    """Palabras ficticias, en el orden del sílabo: [{level, order, hanzi, pinyin, senses: [...]}]."""
    rnd = random.Random(seed)
    per_level = per_level or WORDS_PER_LEVEL
    pool = [chr(c) for c in range(0x4E00, 0x4E00 + 2500)]  # bloque CJK; pocos caracteres para que se repitan entre palabras
    seen: set[str] = set()
    words = []
    for level, count in enumerate(per_level, start=1):
        for order in range(1, count + 1):
            while True:
                length = rnd.choices([1, 2, 3, 4], [15, 65, 12, 8])[0]
                hanzi = "".join(rnd.choice(pool) for _ in range(length))
                if hanzi not in seen:
                    seen.add(hanzi)
                    break
            pinyin = "".join(_syllable(rnd) for _ in range(length))
            senses = []
            for position in range(1 if rnd.random() < 0.7 else 2):
                pos = rnd.choices(list(POS), list(POS.values()))[0]
                meaning = _meaning(rnd, pos)
                senses.append({
                    "position": position, "pos": pos, "meaning": meaning,
                    "examples": [
                        {"zh": f"{rnd.choice(pool)}{hanzi}{rnd.choice(pool)}。", "pinyin": _syllable(rnd) + " " + pinyin,
                         "translation": f"Ejemplo ficticio {n + 1} de «{meaning}»."}
                        for n in range(3)
                    ],
                })
            words.append({"level": level, "order": order, "hanzi": hanzi, "pinyin": pinyin, "senses": senses})
    return words


def strip_tones(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def search_queries(words: list[dict], count: int = 600, seed: int = SEED + 1) -> list[str]:
    """Consultas que hace un estudiante: por hanzi, por pinyin (con y sin tonos, entero o el comienzo) y por
    significado (entero o una parte), más algunas que no encuentran nada."""
    rnd = random.Random(seed)
    queries = []
    for w in rnd.sample(words, count):
        kind = rnd.choice(["hanzi", "hanzi", "pinyin", "pinyin_plain", "pinyin_prefix", "meaning", "meaning", "meaning_part", "miss"])
        if kind == "hanzi":
            h = w["hanzi"]
            start = rnd.randrange(len(h))
            queries.append(h[start:start + rnd.choice([1, 2])] or h)
        elif kind == "pinyin":
            queries.append(w["pinyin"])
        elif kind == "pinyin_plain":
            queries.append(strip_tones(w["pinyin"]))
        elif kind == "pinyin_prefix":
            queries.append(strip_tones(w["pinyin"])[: rnd.choice([2, 3])])
        elif kind == "meaning":
            queries.append(w["senses"][0]["meaning"].split(";")[0])
        elif kind == "meaning_part":
            queries.append(rnd.choice(w["senses"][0]["meaning"].split(";")[0].split()))
        else:
            queries.append(rnd.choice(["zzzz", "qwerty", "xyzxyz", "nada de nada", "kkkk"]))
    return [q for q in queries if len(q.strip()) >= 1]
