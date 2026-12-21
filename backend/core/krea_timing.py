"""Krea T2I icin yaklasik token ve sure carpani. Gercek tokenizer kullanilmaz.
5.2 ASCII karakter/token yerel Ingilizce orneklerden yaklasiktir.
Sure egrisi iki gozleme dayali bir sezgidir; bellek esikleri olculmedi.
"""
import math


def count_characters(metin):
    metin = metin or ""
    return len(metin), sum(ord(c) > 127 for c in metin)


def estimate_tokens(character_count, non_ascii_count=0):
    if character_count <= 0:
        return 0
    non_ascii_count = min(character_count, max(0, non_ascii_count))
    return math.ceil((character_count - non_ascii_count) / 5.2 + non_ascii_count / 3.2)


def sampling_multiplier(token):
    # 128 token baz, 2695 token icin gozlenen ~5.4x farktan sezgisel egri.
    # Farkin tamamini prompt'a baglayan kontrollu olcum henuz yok.
    t = max(0, token)
    return 1 + 4.4 * max(0, (t * t - 128 ** 2) / (2695 ** 2 - 128 ** 2))
