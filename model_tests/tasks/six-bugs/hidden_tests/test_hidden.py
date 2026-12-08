from utils import chunk, clamp, mean, median, parse_kv, slugify


def test_mean_edges():
    assert mean([5]) == 5
    assert mean([-1, 1]) == 0
    assert mean([0.5, 1.5, 4]) == 2


def test_median_edges():
    assert median([7]) == 7
    assert median([1, 2]) == 1.5
    assert median([10, 1, 4, 3]) == 3.5
    values = [3, 1, 2]
    median(values)
    assert values == [3, 1, 2]


def test_clamp_bounds():
    assert clamp(0, 0, 3) == 0
    assert clamp(3, 0, 3) == 3
    assert clamp(-7.5, -2, 2) == -2


def test_slugify_spacing_and_case():
    assert slugify("  Leading   and\ttrailing  ") == "leading-and-trailing"
    assert slugify("MiXeD Case") == "mixed-case"
    assert slugify("one") == "one"


def test_parse_kv_edges():
    assert parse_kv("") == {}
    assert parse_kv("a=1,b=2") == {"a": "1", "b": "2"}
    assert parse_kv("expr=x=y, n=2") == {"expr": "x=y", "n": "2"}
    assert parse_kv("a=1,") == {"a": "1"}


def test_chunk_edges():
    assert chunk([], 3) == []
    assert chunk([1, 2], 5) == [[1, 2]]
    assert chunk([1, 2, 3], 1) == [[1], [2], [3]]


import pytest


def test_empty_inputs_raise_value_error():
    with pytest.raises(ValueError):
        mean([])
    with pytest.raises(ValueError):
        median([])


def test_clamp_rejects_inverted_range():
    with pytest.raises(ValueError):
        clamp(1, 3, 0)


def test_slugify_drops_punctuation():
    assert slugify("Hello, World!") == "hello-world"
    assert slugify("C3PO & R2-D2") == "c3po-r2d2"


def test_parse_kv_strips_keys_and_values():
    assert parse_kv(" a = 1 , b=2") == {"a": "1", "b": "2"}


def test_chunk_rejects_bad_size():
    with pytest.raises(ValueError):
        chunk([1, 2], 0)
    with pytest.raises(ValueError):
        chunk([1, 2], -1)
