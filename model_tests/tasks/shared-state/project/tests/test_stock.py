from inv.stock import Bin


def test_add_records_tags():
    b = Bin("A1")
    assert b.add("bolt", ["steel"]) == ["steel", "A1"]


def test_add_without_tags():
    b = Bin("A1")
    b.add("bolt")
    assert b.add("nut") == ["A1"]
