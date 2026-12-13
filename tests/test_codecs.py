import random

from index.codecs import read_str, read_uint, write_str, write_uint
from index.format import MAX_SCORE, pack_max_score


def test_uint_round_trip():
    rng = random.Random(1)
    values = [0, 1, 127, 128, 16383, 16384, 2**32 - 1, 2**40]
    values += [rng.randrange(2 ** rng.randrange(1, 40)) for _ in range(2000)]
    out = bytearray()
    for v in values:
        write_uint(out, v)
    pos, found = 0, []
    while pos < len(out):
        value, pos = read_uint(out, pos)
        found.append(value)
    assert found == values


def test_str_round_trip():
    for text in ["", "tea", "çà 🫖", "x" * 500, "\ud800"]:
        out = bytearray()
        write_str(out, text)
        assert read_str(out, 0) == (text, len(out))


def test_max_score_rounds_up():
    rng = random.Random(2)
    for value in [0.0, 1.0] + [rng.uniform(0, 40) for _ in range(2000)]:
        assert MAX_SCORE.unpack(pack_max_score(value))[0] >= value
