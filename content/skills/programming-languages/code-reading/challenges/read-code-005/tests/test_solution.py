from starter.solution import halve_steps, has_duplicate, sum_until_negative


def test_sum_stops_before_first_negative():
    assert sum_until_negative([4, 2, -1, 5]) == 6


def test_sum_includes_all_positive_values():
    assert sum_until_negative([1, 2, 3]) == 6


def test_sum_handles_empty_and_negative_first_input():
    assert sum_until_negative([]) == 0
    assert sum_until_negative([-5, 2]) == 0


def test_halve_steps_counts_halvings():
    assert halve_steps(8) == 3
    assert halve_steps(16) == 4
    assert halve_steps(2) == 1


def test_halve_steps_handles_small_inputs():
    assert halve_steps(1) == 0
    assert halve_steps(0) == 0


def test_has_duplicate_detects_repeats():
    assert has_duplicate([1, 2, 1]) is True
    assert has_duplicate([5, 5]) is True


def test_has_duplicate_handles_unique_and_empty_inputs():
    assert has_duplicate([1, 2, 3]) is False
    assert has_duplicate([]) is False


def test_inputs_are_not_mutated():
    values = [4, -1, 2]
    before = values.copy()
    sum_until_negative(values)
    has_duplicate(values)
    assert values == before
