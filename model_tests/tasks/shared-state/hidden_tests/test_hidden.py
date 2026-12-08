from inv.stock import Bin


def test_bins_do_not_share_entries():
    a, b = Bin("A1"), Bin("B2")
    a.add("bolt")
    assert b.items() == []
    assert a.items() == ["bolt"]


def test_callers_tags_unchanged():
    tags = ["steel"]
    b = Bin("A1")
    assert b.add("bolt", tags) == ["steel", "A1"]
    assert tags == ["steel"]
    assert b.add("screw", tags) == ["steel", "A1"]


def test_bulk_add_repeats_only_within_one_call():
    b = Bin("A1")
    assert b.bulk_add(["bolt", "nut", "bolt"]) == 2
    assert b.bulk_add(["bolt"]) == 1
    assert Bin("B2").bulk_add(["nut"]) == 1
    assert b.items() == ["bolt", "nut", "bolt"]


def test_tags_per_item():
    b = Bin("A1")
    b.add("bolt")
    b.add("nut")
    assert [tags for _, tags in b.entries] == [["A1"], ["A1"]]
