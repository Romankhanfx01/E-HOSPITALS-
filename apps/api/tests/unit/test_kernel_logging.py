import structlog

from ehospital.shared.logging import bind_log_context, safe_log_context


def test_safe_log_context_keeps_only_allowed_fields() -> None:
    context = safe_log_context(
        {
            "correlation_id": "req-1",
            "user_id": "u-1",
            "hospital_id": "h-1",
            "branch_id": "b-1",
            "patient_name": "Do not log",
            "cnic": "12345",
        }
    )
    assert context == {
        "correlation_id": "req-1",
        "user_id": "u-1",
        "hospital_id": "h-1",
        "branch_id": "b-1",
    }


def test_bind_log_context_never_binds_phi() -> None:
    structlog.contextvars.clear_contextvars()
    bind_log_context({"correlation_id": "req-1", "patient_name": "Do not log"})
    bound = structlog.contextvars.get_contextvars()
    assert bound == {"correlation_id": "req-1"}
