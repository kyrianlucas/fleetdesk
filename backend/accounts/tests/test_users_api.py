"""
Who can do what on /api/users/.

               list/view   create/edit/deactivate
  anonymous       401              401
  end user        403              403
  technician      200              403
  admin           200              200/201/204
"""
import pytest
from django.urls import reverse

from accounts.models import User

LIST_URL = reverse("user-list")


def detail_url(user):
    return reverse("user-detail", args=[user.pk])


NEW_USER = {
    "username": "new.teacher",
    "email": "new.teacher@school.example",
    "password": "Correct-Horse-Battery-9",
    "role": "end_user",
}


# --- Reading the user list ---------------------------------------------

@pytest.mark.django_db
def test_anonymous_cannot_list_users(api_client):
    assert api_client.get(LIST_URL).status_code == 401


@pytest.mark.django_db
def test_end_user_cannot_list_users(client_for, make_user):
    client = client_for(make_user("end_user"))
    assert client.get(LIST_URL).status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["technician", "admin"])
def test_technicians_and_admins_can_list_users(client_for, make_user, role):
    client = client_for(make_user(role))
    response = client.get(LIST_URL)

    assert response.status_code == 200
    assert "password" not in response.json()[0]  # never leak password hashes


# --- Creating and editing users ----------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("role", ["end_user", "technician"])
def test_non_admins_cannot_create_users(client_for, make_user, role):
    client = client_for(make_user(role))
    assert client.post(LIST_URL, NEW_USER, format="json").status_code == 403


@pytest.mark.django_db
def test_admin_can_create_user_and_password_is_hashed(client_for, make_user):
    client = client_for(make_user("admin"))
    response = client.post(LIST_URL, NEW_USER, format="json")

    assert response.status_code == 201
    created = User.objects.get(username="new.teacher")
    assert created.check_password(NEW_USER["password"])
    assert created.password != NEW_USER["password"]


@pytest.mark.django_db
def test_creating_user_without_password_fails(client_for, make_user):
    client = client_for(make_user("admin"))
    data = {**NEW_USER}
    del data["password"]

    response = client.post(LIST_URL, data, format="json")

    assert response.status_code == 400
    assert "password" in response.json()


@pytest.mark.django_db
def test_weak_passwords_are_rejected(client_for, make_user):
    client = client_for(make_user("admin"))
    response = client.post(LIST_URL, {**NEW_USER, "password": "12345678"}, format="json")

    assert response.status_code == 400
    assert "password" in response.json()


@pytest.mark.django_db
def test_admin_can_promote_user_to_technician(client_for, make_user):
    admin = make_user("admin")
    teacher = make_user("end_user")

    response = client_for(admin).patch(detail_url(teacher), {"role": "technician"}, format="json")

    assert response.status_code == 200
    teacher.refresh_from_db()
    assert teacher.role == User.Role.TECHNICIAN


@pytest.mark.django_db
def test_technician_cannot_promote_themselves(client_for, make_user):
    tech = make_user("technician")
    response = client_for(tech).patch(detail_url(tech), {"role": "admin"}, format="json")

    assert response.status_code == 403
    tech.refresh_from_db()
    assert tech.role == User.Role.TECHNICIAN


# --- Deactivating users ------------------------------------------------

@pytest.mark.django_db
def test_delete_deactivates_instead_of_deleting(client_for, make_user):
    admin = make_user("admin")
    leaver = make_user("end_user")

    response = client_for(admin).delete(detail_url(leaver))

    assert response.status_code == 204
    leaver.refresh_from_db()  # still exists in the database...
    assert leaver.is_active is False  # ...but can no longer log in


@pytest.mark.django_db
def test_admin_cannot_deactivate_themselves(client_for, make_user):
    admin = make_user("admin")
    response = client_for(admin).delete(detail_url(admin))

    assert response.status_code == 400
    admin.refresh_from_db()
    assert admin.is_active
