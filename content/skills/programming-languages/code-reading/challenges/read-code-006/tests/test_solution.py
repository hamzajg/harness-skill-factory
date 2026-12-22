from starter.solution import first_repeated


def test_empty_and_unique_inputs_return_none():
    assert first_repeated([]) is None
    assert first_repeated(["a", "b", "c"]) is None


def test_first_element_repeated_later():
    assert first_repeated(["a", "b", "a"]) == "a"


def test_later_element_is_first_duplicate():
    assert first_repeated(["a", "b", "b", "a"]) == "b"


def test_multiple_duplicates_return_first_repeated_value():
    assert first_repeated(["x", "y", "z", "y", "x"]) == "y"


def test_input_is_not_mutated():
    values = ["a", "b", "b"]
    first_repeated(values)
    assert values == ["a", "b", "b"]
