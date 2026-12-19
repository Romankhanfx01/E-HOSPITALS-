import pytest

from ehospital.shared.pagination import PageRequest


def test_page_request_defaults() -> None:
    request = PageRequest()
    assert request.page == 1
    assert request.page_size == 20
    assert request.offset == 0


def test_page_request_offset_and_next() -> None:
    request = PageRequest(page=2, page_size=10)
    assert request.offset == 10
    assert request.next().page == 3


@pytest.mark.parametrize("page,size", [(0, 20), (1, 0), (1, 101), (-1, 10)])
def test_page_request_rejects_out_of_range(page: int, size: int) -> None:
    with pytest.raises(ValueError):
        PageRequest(page=page, page_size=size)
