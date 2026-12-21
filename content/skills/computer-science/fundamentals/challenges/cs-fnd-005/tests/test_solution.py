import inspect

import pytest

from starter import solution
from starter.solution import LRUCache


def test_rejects_non_positive_capacity():
    with pytest.raises(ValueError):
        LRUCache(0)
    with pytest.raises(ValueError):
        LRUCache(-3)


def test_basic_get_put_and_missing_key():
    cache = LRUCache(2)
    cache.put(1, 10)
    cache.put(2, 20)
    assert cache.get(1) == 10
    assert cache.get(2) == 20
    assert cache.get(99) is None


def test_insertion_evicts_least_recently_used():
    cache = LRUCache(2)
    cache.put(1, 1)
    cache.put(2, 2)
    cache.put(3, 3)
    assert cache.get(1) is None
    assert cache.get(2) == 2
    assert cache.get(3) == 3


def test_get_refreshes_recency():
    cache = LRUCache(2)
    cache.put(1, 1)
    cache.put(2, 2)
    assert cache.get(1) == 1
    cache.put(3, 3)
    assert cache.get(2) is None
    assert cache.get(1) == 1
    assert cache.get(3) == 3


def test_update_refreshes_recency_and_value():
    cache = LRUCache(2)
    cache.put(1, 1)
    cache.put(2, 2)
    cache.put(1, 100)
    cache.put(3, 3)
    assert cache.get(2) is None
    assert cache.get(1) == 100
    assert cache.get(3) == 3


def test_capacity_one_keeps_only_the_latest_key():
    cache = LRUCache(1)
    cache.put(1, 1)
    assert cache.get(1) == 1
    cache.put(2, 2)
    assert cache.get(1) is None
    assert cache.get(2) == 2


def test_does_not_use_forbidden_helpers():
    source = inspect.getsource(solution)
    assert "OrderedDict" not in source
    assert "lru_cache" not in source


def test_many_operations_keep_only_the_most_recent_keys():
    cache = LRUCache(3)
    for key in range(1000):
        cache.put(key, key * 2)
    assert cache.get(996) is None
    assert cache.get(997) == 1994
    assert cache.get(998) == 1996
    assert cache.get(999) == 1998
    assert cache.get(0) is None
