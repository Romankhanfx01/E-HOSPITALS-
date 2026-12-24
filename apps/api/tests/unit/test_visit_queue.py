from datetime import UTC, datetime
from uuid import uuid4

import pytest

from ehospital.modules.reception.domain.visit import Token, TokenStatus, Visit


def visit():
    return Visit.check_in(
        visit_no="V-1",
        hospital_id=uuid4(),
        branch_id=uuid4(),
        patient_id=uuid4(),
        visit_type="OPD",
        department_id=None,
        appointment_id=None,
        checked_in_at=datetime.now(UTC),
    )


def test_token_queue_state_machine_allows_recall():
    t = Token.issue(
        visit=visit(),
        token_no="A-1",
        priority="NORMAL",
        issued_at=datetime.now(UTC),
        department_id=None,
        doctor_id=None,
    )
    t = t.transition(TokenStatus.CALLED, at=datetime.now(UTC))
    assert t.status is TokenStatus.CALLED
    assert t.transition(TokenStatus.WAITING, at=datetime.now(UTC)).status is TokenStatus.WAITING


def test_token_rejects_completed_to_waiting():
    t = Token.issue(
        visit=visit(),
        token_no="A-1",
        priority="NORMAL",
        issued_at=datetime.now(UTC),
        department_id=None,
        doctor_id=None,
    )
    t = (
        t.transition(TokenStatus.CALLED, at=datetime.now(UTC))
        .transition(TokenStatus.IN_CONSULTATION, at=datetime.now(UTC))
        .transition(TokenStatus.COMPLETED, at=datetime.now(UTC))
    )
    with pytest.raises(ValueError, match="invalid token transition"):
        t.transition(TokenStatus.WAITING, at=datetime.now(UTC))


def test_token_requires_open_visit():
    closed = visit().close(datetime.now(UTC))
    with pytest.raises(ValueError, match="open visit"):
        Token.issue(
            visit=closed,
            token_no="A-1",
            priority="NORMAL",
            issued_at=datetime.now(UTC),
            department_id=None,
            doctor_id=None,
        )
