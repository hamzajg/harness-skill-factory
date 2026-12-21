from starter.solution import EventLog, add_item, clone_grid


def test_default_argument_is_not_shared_between_calls():
    assert add_item(1) == [1]
    assert add_item(2) == [2]
    assert add_item(3, [10]) == [10, 3]


def test_add_item_does_not_mutate_input():
    items = [1, 2]
    result = add_item(3, items)

    assert result == [1, 2, 3]
    assert items == [1, 2]
    assert result is not items


def test_clone_grid_rows_are_independent():
    original = [[1, 2], [3, 4]]
    clone = clone_grid(original)

    assert clone == original
    assert clone is not original
    assert clone[0] is not original[0]

    clone[0].append(99)
    assert original == [[1, 2], [3, 4]]

    original[1][0] = -1
    assert clone[1] == [3, 4]


def test_event_log_instances_do_not_share_state():
    first = EventLog()
    second = EventLog()

    first.add("first-event")
    second.add("second-event")

    assert first.snapshot() == ["first-event"]
    assert second.snapshot() == ["second-event"]


def test_event_log_snapshot_is_isolated_from_later_changes():
    log = EventLog()
    log.add("a")
    snapshot = log.snapshot()
    log.add("b")

    assert snapshot == ["a"]
    assert log.snapshot() == ["a", "b"]
