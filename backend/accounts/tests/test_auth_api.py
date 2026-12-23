"""Tests for the auth API: /api/auth/csrf/, register/, login/, logout/, me/.

These tests use APIClient(enforce_csrf_checks=True). Django's test clients normally skip CSRF
checks to make testing easier, so a test client in that default mode can't prove our CSRF
protection works. With enforce_csrf_checks=True, it is checked exactly as for a real browser.
"""

import pytest
from django.contrib.sessions.models import Session
from rest_framework.test import APIClient

from accounts.models import User
from accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

PASSWORD = "kaveri-nights-2026"


# --- Fixtures and helpers ------------------------------------------------------------------------


@pytest.fixture
def browser():
    """An API client that enforces CSRF and keeps cookies, like a real browser.

    (Named `browser`, not `client`, so it doesn't hide pytest-django's own `client` fixture.)
    """
    return APIClient(enforce_csrf_checks=True)


@pytest.fixture
def user():
    return UserFactory(username="asha", email="asha@example.com", password=PASSWORD)


def csrf_token(browser):
    """Return the CSRF token the browser should send, fetching the cookie first if needed.

    It keeps cookies between requests (browser.cookies), like a real browser.
    """
    if "csrftoken" not in browser.cookies:
        browser.get("/api/auth/csrf/")
    return browser.cookies["csrftoken"].value


def post(browser, url, data=None, token=None):
    """POST JSON with the X-CSRFToken header, as the UI will do. token=None fetches a valid one."""
    return browser.post(
        url, data or {}, format="json", HTTP_X_CSRFTOKEN=token or csrf_token(browser)
    )


def log_in(browser, username="asha", password=PASSWORD):
    return post(browser, "/api/auth/login/", {"username": username, "password": password})


# --- CSRF cookie ---------------------------------------------------------------------------------


def test_csrf_endpoint_sets_the_cookie(browser):
    response = browser.get("/api/auth/csrf/")

    assert response.status_code == 200
    assert browser.cookies["csrftoken"].value


# --- Me ------------------------------------------------------------------------------------------


def test_me_returns_401_when_logged_out(browser):
    response = browser.get("/api/auth/me/")

    assert response.status_code == 401
    # HTTP requires a 401 to say how to authenticate; our auth class sends this header.
    assert response["WWW-Authenticate"] == 'Session realm="api"'


def test_me_returns_the_logged_in_user(browser, user):
    log_in(browser)

    response = browser.get("/api/auth/me/")

    assert response.status_code == 200
    assert response.json() == {
        "id": user.id,
        "username": "asha",
        "email": "asha@example.com",
        "first_name": "",
        "is_theatre_manager": False,
    }


# --- Login ---------------------------------------------------------------------------------------


def test_login_creates_a_session_for_the_user(browser, user):
    response = log_in(browser)

    assert response.status_code == 200
    assert response.json()["username"] == "asha"
    # The browser now holds a "sessionid" cookie...
    session_key = browser.cookies["sessionid"].value
    # ...which points at a row in the django_session table that stores the user's id.
    session = Session.objects.get(session_key=session_key)
    assert session.get_decoded()["_auth_user_id"] == str(user.id)


def test_login_switches_to_a_new_session_id(browser, user):
    """Protection against session fixation: an id from before login is useless after it."""
    browser.get("/api/auth/csrf/")
    browser.session.save()  # make sure the browser has a session id before logging in
    before = browser.cookies["sessionid"].value

    log_in(browser)

    assert browser.cookies["sessionid"].value != before
    assert not Session.objects.filter(session_key=before).exists()


def test_login_rotates_the_csrf_token(browser, user):
    """Django issues a new CSRF token at login, so a token seen before login stops working."""
    old_token = csrf_token(browser)
    log_in(browser)

    response = post(browser, "/api/auth/logout/", token=old_token)

    assert response.status_code == 403
    assert browser.cookies["csrftoken"].value != old_token


@pytest.mark.parametrize(
    "username, password",
    [("asha", "wrong-password"), ("nobody", PASSWORD)],
    ids=["wrong password", "unknown user"],
)
def test_login_failures_give_the_same_message(browser, user, username, password):
    """The message never reveals whether the username exists."""
    response = log_in(browser, username, password)

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "code": "validation_error",
            "message": "Invalid username or password.",
            "fields": {},
        }
    }
    assert "sessionid" not in browser.cookies


def test_inactive_user_cannot_log_in(browser, user):
    user.is_active = False
    user.save()

    assert log_in(browser).status_code == 400


def test_login_requires_both_fields(browser):
    response = post(browser, "/api/auth/login/", {})

    assert response.status_code == 400
    assert set(response.json()["error"]["fields"]) == {"username", "password"}


def test_login_does_not_accept_get(browser):
    assert browser.get("/api/auth/login/").status_code == 405


# --- CSRF protection on every POST ---------------------------------------------------------------


@pytest.mark.parametrize("url", ["/api/auth/register/", "/api/auth/login/", "/api/auth/logout/"])
def test_post_without_csrf_token_is_rejected(browser, user, url):
    """No X-CSRFToken header at all: refused with 403, before any work is done."""
    browser.get("/api/auth/csrf/")  # the cookie alone is not enough

    response = browser.post(url, {"username": "asha", "password": PASSWORD}, format="json")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert response.json()["error"]["message"].startswith("CSRF Failed")


@pytest.mark.parametrize("url", ["/api/auth/register/", "/api/auth/login/", "/api/auth/logout/"])
def test_post_with_wrong_csrf_token_is_rejected(browser, user, url):
    csrf_token(browser)

    response = post(browser, url, {"username": "asha", "password": PASSWORD}, token="x" * 64)

    assert response.status_code == 403


def test_logged_in_post_without_csrf_token_is_rejected(browser, user):
    """Once logged in, the session cookie alone must never be enough to change anything."""
    log_in(browser)

    response = browser.post("/api/auth/logout/")

    assert response.status_code == 403
    assert browser.get("/api/auth/me/").status_code == 200  # still logged in


def test_login_csrf_attack_is_blocked(browser, user):
    """'Login CSRF': another site can't log your browser into an account without the token."""
    response = browser.post(
        "/api/auth/login/", {"username": "asha", "password": PASSWORD}, format="json"
    )

    assert response.status_code == 403
    assert "sessionid" not in browser.cookies


# --- Register ------------------------------------------------------------------------------------


def test_register_creates_a_user_and_logs_them_in(browser):
    response = post(
        browser,
        "/api/auth/register/",
        {"username": "ravi", "email": "ravi@example.com", "password": PASSWORD},
    )

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        "username": "ravi",
        "email": "ravi@example.com",
        "first_name": "",
        "is_theatre_manager": False,
    }
    assert "password" not in body
    user = User.objects.get(username="ravi")
    assert user.check_password(PASSWORD)
    assert user.password != PASSWORD  # stored hashed
    assert browser.get("/api/auth/me/").json()["username"] == "ravi"


def test_register_rejects_weak_passwords(browser):
    response = post(browser, "/api/auth/register/", {"username": "ravi", "password": "12345"})

    assert response.status_code == 400
    messages = response.json()["error"]["fields"]["password"]
    assert any("too short" in message for message in messages)
    assert any("too common" in message for message in messages)
    assert any("entirely numeric" in message for message in messages)
    assert not User.objects.filter(username="ravi").exists()


def test_register_rejects_password_similar_to_username(browser):
    response = post(
        browser, "/api/auth/register/", {"username": "ravikumar", "password": "ravikumar1"}
    )

    assert response.status_code == 400
    assert "too similar" in response.json()["error"]["fields"]["password"][0]


def test_register_rejects_a_taken_username(browser, user):
    response = post(browser, "/api/auth/register/", {"username": "asha", "password": PASSWORD})

    assert response.status_code == 400
    assert "username" in response.json()["error"]["fields"]


def test_register_requires_username_and_password(browser):
    response = post(browser, "/api/auth/register/", {})

    assert response.status_code == 400
    assert set(response.json()["error"]["fields"]) == {"username", "password"}


# --- Logout --------------------------------------------------------------------------------------


def test_logout_ends_the_session(browser, user):
    log_in(browser)
    session_key = browser.cookies["sessionid"].value

    response = post(browser, "/api/auth/logout/")

    assert response.status_code == 204
    assert not Session.objects.filter(session_key=session_key).exists()
    assert browser.get("/api/auth/me/").status_code == 401


def test_logout_when_already_logged_out_is_fine(browser):
    assert post(browser, "/api/auth/logout/").status_code == 204


# --- first_name ----------------------------------------------------------------------------------


def test_register_with_first_name_shows_it_in_me(browser):
    response = post(
        browser,
        "/api/auth/register/",
        {"username": "meera", "password": PASSWORD, "first_name": "Meera"},
    )

    assert response.status_code == 201
    assert response.json()["first_name"] == "Meera"
    assert User.objects.get(username="meera").first_name == "Meera"
    assert browser.get("/api/auth/me/").json()["first_name"] == "Meera"


def test_first_name_longer_than_150_characters_is_rejected(browser):
    response = post(
        browser,
        "/api/auth/register/",
        {"username": "longname", "password": PASSWORD, "first_name": "A" * 151},
    )

    assert response.status_code == 400
    assert set(response.json()["error"]["fields"]) == {"first_name"}
    assert not User.objects.filter(username="longname").exists()
