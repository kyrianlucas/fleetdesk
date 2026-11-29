from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.fixture
def client():
    return APIClient()


@pytest.mark.django_db
def test_health_ok_when_database_and_redis_are_up(client):
    # The test database is real; we fake Redis so the test runs anywhere.
    with patch("core.views.check_redis", return_value=True):
        response = client.get(reverse("health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "redis": "ok"}


@pytest.mark.django_db
def test_health_returns_503_when_redis_is_down(client):
    with patch("core.views.check_redis", return_value=False):
        response = client.get(reverse("health"))

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["redis"] == "error"


@pytest.mark.django_db
def test_health_returns_503_when_database_is_down(client):
    with (
        patch("core.views.check_database", return_value=False),
        patch("core.views.check_redis", return_value=True),
    ):
        response = client.get(reverse("health"))

    assert response.status_code == 503
    assert response.json()["database"] == "error"


def test_health_needs_no_login(client):
    """Monitoring tools must be able to call it without credentials."""
    with (
        patch("core.views.check_database", return_value=True),
        patch("core.views.check_redis", return_value=True),
    ):
        response = client.get(reverse("health"))

    assert response.status_code == 200
