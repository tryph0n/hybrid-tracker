"""The marker that lets a run leave out the tests of the real French catalogue."""

import conftest


class Item:
    def __init__(self, *fixturenames):
        self.fixturenames = fixturenames
        self.marks = []

    def add_marker(self, mark):
        self.marks.append(mark)


def test_only_a_test_with_the_real_french_catalogue_gets_the_real_french_marker():
    real, marked = Item("real_french_catalogue"), Item("marked_french_catalogue")
    conftest.pytest_collection_modifyitems([real, marked])
    assert [mark.name for mark in real.marks] == ["real_french"]
    assert marked.marks == []
