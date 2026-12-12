import pytest

from imagetacker.history import UndoStack


def test_push_undo_lifo():
    s = UndoStack[int]()
    s.push(1)
    s.push(2)
    assert s.can_undo and len(s) == 2
    assert s.undo() == 2
    assert s.undo() == 1
    assert s.undo() is None
    assert not s.can_undo


def test_limit_drops_oldest():
    s = UndoStack[int](limit=2)
    for i in range(5):
        s.push(i)
    assert [s.undo(), s.undo(), s.undo()] == [4, 3, None]


def test_invalid_limit():
    with pytest.raises(ValueError):
        UndoStack(limit=0)
