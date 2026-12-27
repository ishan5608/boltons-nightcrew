import pytest

from boltons.queueutils import (SortedPriorityQueue, HeapPriorityQueue,
                                BasePriorityQueue)

QUEUE_TYPES = [HeapPriorityQueue, SortedPriorityQueue]


def _test_priority_queue(queue_type):
    pq = queue_type()
    item1 = 'a'
    item2 = 'b'
    item3 = 'c'
    pq.add(item1)
    pq.remove(item1)

    # integer priorities
    pq.add(item1, 2)
    pq.add(item2, 9)
    pq.add(item3, 7)
    assert len(pq) == 3
    assert item2 == pq.pop()
    assert len(pq) == 2
    assert item3 == pq.pop()
    assert len(pq) == 1
    assert item1 == pq.pop()
    assert len(pq) == 0

    # float priorities
    pq.add(item1, 0.2)
    pq.add(item2, 0.9)
    pq.add(item3, 0.7)
    assert len(pq) == 3
    assert item2 == pq.pop()
    assert len(pq) == 2
    assert item3 == pq.pop()
    assert len(pq) == 1
    assert item1 == pq.pop()
    assert len(pq) == 0

    try:
        pq.pop()
    except IndexError:
        pass
    else:
        assert False, 'priority queue should be empty'
    return


def test_heap_queue():
    _test_priority_queue(HeapPriorityQueue)


def test_sorted_queue():
    _test_priority_queue(SortedPriorityQueue)


@pytest.mark.parametrize('queue_type', QUEUE_TYPES)
def test_readd_changes_priority(queue_type):
    pq = queue_type()
    pq.add('a', 1)
    pq.add('b', 2)
    pq.add('a', 3)
    assert len(pq) == 2
    assert pq.peek() == 'a'
    assert pq.pop() == 'a'
    assert pq.pop() == 'b'


@pytest.mark.parametrize('queue_type', QUEUE_TYPES)
def test_peek_and_pop_default(queue_type):
    pq = queue_type()
    assert pq.peek(default=None) is None
    assert pq.pop(default='empty') == 'empty'
    with pytest.raises(IndexError, match='peek on empty queue'):
        pq.peek()
    with pytest.raises(IndexError, match='pop on empty queue'):
        pq.pop()


@pytest.mark.parametrize('queue_type', QUEUE_TYPES)
def test_removed_entries_culled(queue_type):
    pq = queue_type()
    pq.add('a', 2)
    pq.add('b', 1)
    pq.remove('a')
    assert pq.peek() == 'b'
    pq.remove('b')
    assert pq.peek(default='none') == 'none'
    with pytest.raises(KeyError):
        pq.remove('b')


@pytest.mark.parametrize('queue_type', QUEUE_TYPES)
def test_custom_priority_key(queue_type):
    pq = queue_type(priority_key=lambda p: p)
    pq.add('low', 1)
    pq.add('high', 5)
    assert pq.pop() == 'low'


def test_unexpected_kwargs():
    with pytest.raises(TypeError, match='unexpected keyword arguments'):
        HeapPriorityQueue(bogus=True)


def test_base_abstract_entry_methods():
    backend = []
    assert BasePriorityQueue._push_entry(backend, [0, 0, 'a']) is None
    assert BasePriorityQueue._pop_entry(backend) is None
    assert backend == []
