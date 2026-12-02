"""Login (JWT) and the /me endpoint."""
import pytest
from django.urls import reverse
from rest_framework.throttling import ScopedRateThrottle

from conftest import TEST_PASSWORD


def login(api_client, username, password=TEST_PASSWORD):
    return api_client.post(
        reverse("token_obtain"), {"username": username, "password": password}, format="json"
    )


@pytest.mark.django_db
def test_login_returns_access_and_refresh_tokens(api_client, make_user):
    user = make_user()
    response = login(api_client, user.username)

    assert response.status_code == 200
    assert {"access", "refresh"} <= response.json().keys()


@pytest.mark.django_db
def test_login_with_wrong_password_is_rejected(api_client, make_user):
    user = make_user()
    response = login(api_client, user.username, password="wrong")
    assert response.status_code == 401


@pytest.mark.django_db
def test_deactivated_user_cannot_log_in(api_client, make_user):
    user = make_user(is_active=False)
    response = login(api_client, user.username)
    assert response.status_code == 401


@pytest.mark.django_db
def test_me_returns_my_role_when_using_the_access_token(api_client, make_user):
    user = make_user("technician")
    access = login(api_client, user.username).json()["access"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    response = api_client.get(reverse("me"))

    assert response.status_code == 200
    assert response.json()["username"] == user.username
    assert response.json()["role"] == "technician"


@pytest.mark.django_db
def test_me_requires_login(api_client):
    assert api_client.get(reverse("me")).status_code == 401


@pytest.mark.django_db
def test_garbage_token_is_rejected(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
    assert api_client.get(reverse("me")).status_code == 401


@pytest.mark.django_db
def test_refresh_token_gives_a_new_access_token(api_client, make_user):
    user = make_user()
    refresh = login(api_client, user.username).json()["refresh"]

    response = api_client.post(reverse("token_refresh"), {"refresh": refresh}, format="json")

    assert response.status_code == 200
    assert "access" in response.json()


@pytest.mark.django_db
def test_refresh_for_a_deleted_user_is_401_not_a_crash(api_client, make_user):
    """Found in a browser test: an old tab still held a refresh token for a deleted user."""
    user = make_user()
    refresh = login(api_client, user.username).json()["refresh"]
    user.delete()

    response = api_client.post(reverse("token_refresh"), {"refresh": refresh}, format="json")

    assert response.status_code == 401


@pytest.mark.django_db
def test_refresh_for_a_deactivated_user_is_refused(api_client, make_user):
    user = make_user()
    refresh = login(api_client, user.username).json()["refresh"]
    user.is_active = False
    user.save()

    response = api_client.post(reverse("token_refresh"), {"refresh": refresh}, format="json")

    assert response.status_code == 401


@pytest.mark.django_db
def test_login_is_rate_limited(api_client, make_user, monkeypatch):
    """Stops attackers from guessing passwords quickly (brute force)."""
    # Lower the limit to 3/minute just for this test (monkeypatch undoes it afterwards).
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"login": "3/minute"})
    user = make_user()

    codes = [login(api_client, user.username, "wrong").status_code for _ in range(4)]

    assert codes == [401, 401, 401, 429]  # 429 = Too Many Requests
