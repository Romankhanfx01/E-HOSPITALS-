from ehospital.shared.errors import AppError, error_envelope


def test_error_envelope_has_stable_shape() -> None:
    error = AppError(
        code="PATIENT_DUPLICATE", message="Possible duplicate patient", status_code=409
    )
    envelope = error_envelope(error, correlation_id="abc-123")
    assert envelope == {
        "code": "PATIENT_DUPLICATE",
        "message": "Possible duplicate patient",
        "correlation_id": "abc-123",
    }


def test_error_envelope_never_leaks_internals() -> None:
    error = AppError(code="INTERNAL", message="Request could not be completed")
    envelope = error_envelope(error)
    assert "traceback" not in str(envelope).lower()
    assert error.status_code == 400
