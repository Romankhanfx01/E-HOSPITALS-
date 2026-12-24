from uuid import uuid4

import pytest

from ehospital.modules.clinical.domain.consultation import Consultation, ConsultationStatus


def test_finalize_requires_content():
    c = Consultation.start(uuid4(), uuid4(), uuid4(), uuid4())
    with pytest.raises(ValueError):
        c.finalize()


def test_finalize_is_immutable():
    c = Consultation.start(uuid4(), uuid4(), uuid4(), uuid4())
    c = Consultation(c.id, c.hospital_id, c.branch_id, c.visit_id, c.doctor_id, "note", None, None)
    assert c.finalize().status is ConsultationStatus.FINAL
    with pytest.raises(ValueError):
        c.finalize().finalize()
