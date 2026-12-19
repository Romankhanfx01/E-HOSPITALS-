"""TDD tests for the password policy (AUTH-002)."""

import pytest

from ehospital.modules.identity.domain.password_policy import PasswordPolicy


class TestPasswordPolicy:
    def test_valid_password_passes(self) -> None:
        PasswordPolicy.validate("SecurePass123", username="doctor.ahmed")

    def test_short_password_rejected_with_reason(self) -> None:
        with pytest.raises(ValueError, match="fewer than 10 characters"):
            PasswordPolicy.validate("short", username="doctor.ahmed")

    def test_password_equal_to_username_rejected(self) -> None:
        with pytest.raises(ValueError, match="equal to username"):
            PasswordPolicy.validate("doctor.ahmed", username="doctor.ahmed")

    def test_common_password_rejected(self) -> None:
        with pytest.raises(ValueError, match="common or breached password"):
            PasswordPolicy.validate("common123", username="doctor.ahmed")

    def test_breached_password_rejected(self) -> None:
        with pytest.raises(ValueError, match="common or breached password"):
            PasswordPolicy.validate("password123", username="doctor.ahmed")

    def test_username_containing_password_rejected(self) -> None:
        with pytest.raises(ValueError, match="equal to username"):
            PasswordPolicy.validate("doctor.ahmed2026", username="doctor.ahmed2026")
