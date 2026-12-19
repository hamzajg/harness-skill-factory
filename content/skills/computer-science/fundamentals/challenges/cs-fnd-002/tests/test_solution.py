from starter.solution import linear_search


def test_returns_first_matching_index():
    assert linear_search([4, 2, 7, 2], 2) == 1


def test_returns_minus_one_when_missing():
    assert linear_search([4, 2, 7], 9) == -1


def test_handles_empty_list():
    assert linear_search([], 3) == -1


def test_handles_first_and_last_positions():
    values = [5, 8, 11]
    assert linear_search(values, 5) == 0
    assert linear_search(values, 11) == 2


def test_does_not_mutate_input():
    values = [3, 1, 4]
    before = values.copy()
    linear_search(values, 4)
    assert values == before
