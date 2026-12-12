"""Pila de deshacer genérica y acotada."""

from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class UndoStack(Generic[T]):
    def __init__(self, limit: int = 50) -> None:
        if limit < 1:
            raise ValueError("limit debe ser >= 1")
        self._limit = limit
        self._items: list[T] = []

    def push(self, state: T) -> None:
        """Guarda un estado previo a un cambio."""
        self._items.append(state)
        if len(self._items) > self._limit:
            del self._items[0]

    def undo(self) -> T | None:
        """Devuelve el último estado guardado (o None si no hay)."""
        return self._items.pop() if self._items else None

    def clear(self) -> None:
        self._items.clear()

    @property
    def can_undo(self) -> bool:
        return bool(self._items)

    def __len__(self) -> int:
        return len(self._items)
