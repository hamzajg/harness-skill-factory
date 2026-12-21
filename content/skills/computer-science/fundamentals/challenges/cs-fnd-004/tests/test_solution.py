from starter.solution import binary_search_first


def test_empty_and_single_element():
    assert binary_search_first([], 5) == -1
    assert binary_search_first([5], 5) == 0
    assert binary_search_first([5], 4) == -1
    assert binary_search_first([5], 6) == -1


def test_finds_unique_targets_and_boundaries():
    values = [-10, -2, 0, 4, 9, 15, 22]
    assert binary_search_first(values, -10) == 0
    assert binary_search_first(values, 4) == 3
    assert binary_search_first(values, 22) == 6
    assert binary_search_first(values, -99) == -1
    assert binary_search_first(values, 100) == -1
    assert binary_search_first(values, 5) == -1


def test_returns_first_index_with_duplicates():
    assert binary_search_first([1, 2, 2, 2, 3, 4], 2) == 1
    assert binary_search_first([2, 2, 2, 2], 2) == 0
    assert binary_search_first([1, 1, 2, 3, 3, 3], 3) == 3


def test_does_not_mutate_input():
    values = [1, 3, 3, 5, 7]
    before = values.copy()
    assert binary_search_first(values, 3) == 1
    assert values == before


def test_handles_large_sorted_input():
    values = list(range(0, 200_000, 2))
    assert binary_search_first(values, 123_456) == 61_728
    assert binary_search_first(values, 123_457) == -1
