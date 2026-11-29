import pytest

from accounts.models import User


@pytest.mark.django_db
def test_new_users_are_end_users_by_default():
    user = User.objects.create_user(username="alice", password="x")
    assert user.role == User.Role.END_USER
    assert not user.is_technician
    assert not user.is_admin_role


@pytest.mark.django_db
def test_createsuperuser_makes_a_fleetdesk_admin():
    user = User.objects.create_superuser(username="boss", password="x")
    assert user.role == User.Role.ADMIN
    assert user.is_admin_role


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("role", "is_tech", "is_admin"),
    [
        (User.Role.END_USER, False, False),
        (User.Role.TECHNICIAN, True, False),
        (User.Role.ADMIN, True, True),  # admins can do everything techs can
    ],
)
def test_role_helpers(make_user, role, is_tech, is_admin):
    user = make_user(role)
    assert user.is_technician is is_tech
    assert user.is_admin_role is is_admin


@pytest.mark.django_db
def test_passwords_are_hashed_not_stored_in_plain_text(make_user):
    user = make_user()
    assert "Sup3r-Secret-Pass!" not in user.password
    assert user.check_password("Sup3r-Secret-Pass!")


def test_real_app_uses_a_strong_password_hasher():
    # Read the hasher list from settings.py itself (the test fixture swaps it for speed).
    from config import settings as app_settings

    hashers = getattr(app_settings, "PASSWORD_HASHERS", None)
    assert hashers is None or "MD5" not in hashers[0]  # None = Django's default (PBKDF2)
