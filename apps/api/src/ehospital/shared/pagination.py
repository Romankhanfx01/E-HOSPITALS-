"""Consistent pagination for every list endpoint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class PageRequest:
    page: int = 1
    page_size: int = 20
    max_page_size: ClassVar[int] = 100

    def __post_init__(self) -> None:
        if self.page < 1:
            raise ValueError("page must be at least 1")
        if not 1 <= self.page_size <= self.max_page_size:
            raise ValueError(f"page_size must be between 1 and {self.max_page_size}")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    def next(self) -> PageRequest:
        return PageRequest(page=self.page + 1, page_size=self.page_size)


@dataclass(frozen=True)
class Page[T]:
    items: tuple[T, ...]
    total: int
    request: PageRequest
