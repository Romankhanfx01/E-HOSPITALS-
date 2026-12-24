from uuid import uuid4

import pytest

from ehospital.modules.order_composer.domain.order import Order, OrderKind, OrderLine, PaymentStatus


def test_order_requires_line_and_calculates_total():
    line = OrderLine(uuid4(), "CBC", "Complete blood count", 2, 1500)
    order = Order.create(
        hospital_id=uuid4(),
        branch_id=uuid4(),
        patient_id=uuid4(),
        encounter_id=None,
        kind=OrderKind.LAB,
        lines=(line,),
        indication=None,
        priority="routine",
        payment_required=True,
    )
    assert order.total_minor == 3000
    assert order.payment_status is PaymentStatus.PENDING


def test_credit_requires_reason():
    with pytest.raises(ValueError, match="override reason"):
        Order.create(
            hospital_id=uuid4(),
            branch_id=uuid4(),
            patient_id=uuid4(),
            encounter_id=None,
            kind=OrderKind.RADIOLOGY,
            lines=(OrderLine(uuid4(), "XR", "X-ray"),),
            indication=None,
            priority="urgent",
            credit_authorized=True,
        )
