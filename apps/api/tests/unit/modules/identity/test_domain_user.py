"""TDD tests for User domain entity - written first, should fail initially."""

from uuid import uuid4

import pytest

from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import (
    Email,
    FailedLoginAttempts,
    PasswordHash,
    Username,
)


class TestUser:
    def test_create_active_user_with_valid_email_and_username(self) -> None:
        user = User.create(
            username="doctor.ahmed",
            email=Email("doctor.ahmed@hospital.pk"),
            full_name="Dr. Ahmed Khan",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        assert user.username.value == "doctor.ahmed"
        assert user.email.value == "doctor.ahmed@hospital.pk"
        assert user.full_name == "Dr. Ahmed Khan"
        assert user.status == UserStatus.ACTIVE
        assert user.failed_login_attempts.value == 0
        assert user.totp_secret is None

    def test_user_rejects_invalid_email(self) -> None:
        with pytest.raises(ValueError, match="Invalid email"):
            User.create(
                username="doctor.ahmed",
                email=Email("not-an-email"),
                full_name="Dr. Ahmed Khan",
                password_hash=PasswordHash.from_plain("SecurePass123"),
                hospital_id=uuid4(),
                branch_id=uuid4(),
            )

    def test_user_rejects_empty_username(self) -> None:
        with pytest.raises(ValueError, match="Username"):
            User.create(
                username="",
                email=Email("doctor@hospital.pk"),
                full_name="Dr. Ahmed Khan",
                password_hash=PasswordHash.from_plain("SecurePass123"),
                hospital_id=uuid4(),
                branch_id=uuid4(),
            )

    def test_user_rejects_whitespace_username(self) -> None:
        with pytest.raises(ValueError, match="Username"):
            User.create(
                username="   ",
                email=Email("doctor@hospital.pk"),
                full_name="Dr. Ahmed Khan",
                password_hash=PasswordHash.from_plain("SecurePass123"),
                hospital_id=uuid4(),
                branch_id=uuid4(),
            )

    def test_user_tracks_failed_login_attempts(self) -> None:
        user = User.create(
            username="doctor.ahmed",
            email=Email("doctor.ahmed@hospital.pk"),
            full_name="Dr. Ahmed Khan",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        user.record_failed_login()
        assert user.failed_login_attempts.value == 1
        user.record_failed_login()
        assert user.failed_login_attempts.value == 2

    def test_user_locks_after_five_failed_attempts(self) -> None:
        user = User.create(
            username="doctor.ahmed",
            email=Email("doctor.ahmed@hospital.pk"),
            full_name="Dr. Ahmed Khan",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        for _ in range(5):
            user.record_failed_login()
        assert user.status == UserStatus.LOCKED
        assert user.failed_login_attempts.value == 5

    def test_locked_user_cannot_login_even_with_correct_password(self) -> None:
        user = User.create(
            username="doctor.ahmed",
            email=Email("doctor.ahmed@hospital.pk"),
            full_name="Dr. Ahmed Khan",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        for _ in range(5):
            user.record_failed_login()
        assert user.can_login() is False

    def test_admin_can_unlock_user(self) -> None:
        user = User.create(
            username="doctor.ahmed",
            email=Email("doctor.ahmed@hospital.pk"),
            full_name="Dr. Ahmed Khan",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        for _ in range(5):
            user.record_failed_login()
        user.unlock(by_admin_id=uuid4())
        assert user.status == UserStatus.ACTIVE
        assert user.failed_login_attempts.value == 0

    def test_successful_login_resets_failed_attempts(self) -> None:
        user = User.create(
            username="doctor.ahmed",
            email=Email("doctor.ahmed@hospital.pk"),
            full_name="Dr. Ahmed Khan",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        user.record_failed_login()
        user.record_failed_login()
        user.record_successful_login()
        assert user.failed_login_attempts.value == 0
        assert user.last_login_at is not None

    def test_user_enrolls_totp(self) -> None:
        user = User.create(
            username="super.admin",
            email=Email("admin@hospital.pk"),
            full_name="Super Admin",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        secret = user.enroll_totp()
        assert user.totp_secret is not None
        assert user.totp_enrolled_at is not None
        assert len(secret) >= 16

    def test_user_can_disable_totp(self) -> None:
        user = User.create(
            username="super.admin",
            email=Email("admin@hospital.pk"),
            full_name="Super Admin",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        user.enroll_totp()
        user.disable_totp()
        assert user.totp_secret is None
        assert user.totp_enrolled_at is None

    def test_user_deactivation_revokes_sessions(self) -> None:
        user = User.create(
            username="doctor.ahmed",
            email=Email("doctor.ahmed@hospital.pk"),
            full_name="Dr. Ahmed Khan",
            password_hash=PasswordHash.from_plain("SecurePass123"),
            hospital_id=uuid4(),
            branch_id=uuid4(),
        )
        user.deactivate()
        assert user.status == UserStatus.INACTIVE
        assert user.can_login() is False


class TestEmail:
    def test_valid_emails_accepted(self) -> None:
        assert Email("user@hospital.pk").value == "user@hospital.pk"
        assert Email("user.name@sub.hospital.pk").value == "user.name@sub.hospital.pk"

    def test_invalid_emails_rejected(self) -> None:
        with pytest.raises(ValueError):
            Email("not-an-email")
        with pytest.raises(ValueError):
            Email("@hospital.pk")
        with pytest.raises(ValueError):
            Email("user@")


class TestUsername:
    def test_valid_usernames_accepted(self) -> None:
        assert Username("doctor.ahmed").value == "doctor.ahmed"
        assert Username("nurse_ahmed").value == "nurse_ahmed"
        assert Username("admin-01").value == "admin-01"

    def test_invalid_usernames_rejected(self) -> None:
        with pytest.raises(ValueError):
            Username("")
        with pytest.raises(ValueError):
            Username("   ")
        with pytest.raises(ValueError):
            Username("ab")  # too short
        with pytest.raises(ValueError):
            Username("a" * 51)  # too long


class TestPasswordHash:
    def test_hashes_plain_password(self) -> None:
        hash_obj = PasswordHash.from_plain("SecurePass123")
        assert hash_obj.verify("SecurePass123") is True
        assert hash_obj.verify("WrongPass") is False

    def test_rejects_plain_password_in_verify(self) -> None:
        # Direct hash from store - should not accept plain text as matching
        hash_obj = PasswordHash("$argon2id$v=19$m=65536,t=3,p=4$salt$hash")
        assert hash_obj.verify("SecurePass123") is False


class TestFailedLoginAttempts:
    def test_increments_and_caps_at_five(self) -> None:
        attempts = FailedLoginAttempts(0)
        assert attempts.increment().value == 1
        # Chain increments properly
        attempts2 = attempts.increment().increment().increment().increment().increment()
        assert attempts2.value == 5
        # Further increments stay at 5 (from the capped instance)
        assert attempts2.increment().increment().value == 5

    def test_resets_to_zero(self) -> None:
        attempts = FailedLoginAttempts(3)
        assert attempts.reset().value == 0
