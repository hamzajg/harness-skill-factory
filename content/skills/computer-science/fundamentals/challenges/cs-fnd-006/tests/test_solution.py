from starter.solution import deduplicate_preserving_order


def test_preserves_first_seen_order():
    assert deduplicate_preserving_order([4, 2, 4, 1, 2, 3]) == [4, 2, 1, 3]


def test_repeated_calls_are_independent():
    assert deduplicate_preserving_order([1, 2, 2]) == [1, 2]
    assert deduplicate_preserving_order([3, 1, 3]) == [3, 1]
    assert deduplicate_preserving_order([1, 2]) == [1, 2]


def test_handles_empty_and_already_unique_inputs():
    assert deduplicate_preserving_order([]) == []
    assert deduplicate_preserving_order([5]) == [5]
    assert deduplicate_preserving_order([3, 1, 2]) == [3, 1, 2]


def test_does_not_mutate_input():
    values = [2, 1, 2, 3]
    before = values.copy()
    assert deduplicate_preserving_order(values) == [2, 1, 3]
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


def test_uses_a_hash_based_linear_algorithm():
    _CountingValue.comparisons = 0
    values = [_CountingValue(index) for index in range(500)]
    result = deduplicate_preserving_order(values)

    assert [item.value for item in result] == list(range(500))
    # A list scan performs on the order of 500 * 500 / 2 comparisons.
    assert _CountingValue.comparisons < 5_000
