import pytest

from ehospital.shared.db import UnitOfWork


class FakeSession:
    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        pass


def test_unit_of_work_commits_on_success() -> None:
    session = FakeSession()
    with UnitOfWork(lambda: session):
        pass
    assert session.committed and not session.rolled_back


def test_unit_of_work_rolls_back_on_error() -> None:
    session = FakeSession()
    with pytest.raises(RuntimeError), UnitOfWork(lambda: session):
        raise RuntimeError("boom")
    assert session.rolled_back and not session.committed
