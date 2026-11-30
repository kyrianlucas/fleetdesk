"""
Shared pytest fixtures. A fixture is a helper that tests ask for by name,
e.g. `def test_x(api_client, make_user): ...`
"""
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import User

TEST_PASSWORD = "Sup3r-Secret-Pass!"


@pytest.fixture(autouse=True)
def _clear_cache():
    # Rate-limit counters live in the cache; reset them so tests don't affect each other.
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def _fast_password_hashing(settings):
    # Real password hashing is slow ON PURPOSE (to slow down attackers).
    # In tests we use a fast hasher so the suite runs in seconds. Tests only!
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def _in_memory_channel_layer(settings):
    # Live updates go through Redis in real life; tests use an in-memory stand-in.
    settings.CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def make_user(db):
    """Create a user with a given role: make_user("technician")."""
    counter = {"n": 0}

    def _make(role=User.Role.END_USER, **kwargs):
        counter["n"] += 1
        username = kwargs.pop("username", f"{role}{counter['n']}")
        return User.objects.create_user(
            username=username, password=TEST_PASSWORD, role=role, **kwargs
        )

    return _make


@pytest.fixture
def client_for(api_client):
    """Return an API client already logged in as `user`."""

    def _client_for(user):
        api_client.force_authenticate(user=user)
        return api_client

    return _client_for
