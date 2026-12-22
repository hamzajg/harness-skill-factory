from starter.solution import longest_unique_run


def test_handles_empty_and_single_value():
    assert longest_unique_run([]) == 0
    assert longest_unique_run([7]) == 1


def test_returns_full_length_when_all_values_are_unique():
    assert longest_unique_run([1, 2, 3, 4]) == 4


def test_handles_adjacent_duplicates():
    assert longest_unique_run([5, 5, 5]) == 1


def test_returns_best_run_when_duplicate_is_not_at_left_edge():
    assert longest_unique_run([1, 2, 1]) == 2


def test_shrinks_past_multiple_values_before_duplicate():
    assert longest_unique_run([1, 2, 3, 2]) == 3
    assert longest_unique_run([1, 2, 3, 1, 4]) == 4


def test_continues_after_repeated_duplicates():
    assert longest_unique_run([1, 2, 1, 2, 3]) == 3


def test_does_not_mutate_input():
    values = [1, 2, 1, 3]
    before = values.copy()
    assert longest_unique_run(values) == 3
    assert values == before


class _CountingValue:
    comparisons = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __hash__(self) -> int:
        return hash(self.value)

    def __eq__(self, other: object) -> bool:
        _CountingValue.comparisons += 1
        return isinstance(other, _CountingValue) and self.value == other.value


def test_uses_a_linear_hash_based_algorithm():
    _CountingValue.comparisons = 0
    values = [_CountingValue(index) for index in range(500)]

    assert longest_unique_run(values) == 500
    # A nested scan over all subarrays performs on the order of 500 * 500 / 2 comparisons.
    assert _CountingValue.comparisons < 5_000
