"""Throttling: request limits per IP (anonymous), per user, and a stricter one for login.

The real limits (120/min, 240/min, 5/min) would need hundreds of requests per test, so the
`small_limits` fixture lowers them. Throttle state lives in the cache, which conftest.py clears
before every test.
"""

import pytest
from django.core.cache.backends.locmem import LocMemCache
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!"


@pytest.fixture
def small_limits(monkeypatch):
    """3 anonymous / 5 user / 2 login requests per minute, for this test only.

    Why monkeypatch and not the `settings` fixture: DRF copies the rates onto the throttle class
    (SimpleRateThrottle.THROTTLE_RATES) when it is first imported, so changing settings later
    has no effect on it. monkeypatch swaps the class attribute and restores it afterwards.
    """
    monkeypatch.setattr(
        SimpleRateThrottle, "THROTTLE_RATES", {"anon": "3/min", "user": "5/min", "login": "2/min"}
    )


@pytest.fixture
def user():
    return UserFactory(username="asha", password=PASSWORD)


def statuses(client, count, url="/api/cities/", **extra):
    """Send `count` GET requests and return their status codes."""
    return [client.get(url, **extra).status_code for _ in range(count)]


def test_anonymous_clients_are_limited_per_ip(api_client, small_limits):
    assert statuses(api_client, 4) == [200, 200, 200, 429]


def test_the_429_response(api_client, small_limits):
    statuses(api_client, 3)

    response = api_client.get("/api/cities/")

    assert response.status_code == 429
    assert 0 < int(response["Retry-After"]) <= 60  # seconds until a slot frees up
    assert response.json()["error"]["code"] == "throttled"


def test_each_ip_has_its_own_budget(api_client, small_limits):
    statuses(api_client, 3, REMOTE_ADDR="10.0.0.1")

    assert statuses(api_client, 1, REMOTE_ADDR="10.0.0.2") == [200]
    assert statuses(api_client, 1, REMOTE_ADDR="10.0.0.1") == [429]


def test_logged_in_users_get_the_user_limit(api_client, small_limits, user):
    api_client.force_authenticate(user)  # skip the login request; act as this user

    assert statuses(api_client, 6) == [200, 200, 200, 200, 200, 429]  # 5, not the anon 3


def test_login_has_a_stricter_limit(api_client, small_limits, user):
    def log_in(password):
        payload = {"username": "asha", "password": password}
        return api_client.post("/api/auth/login/", payload, format="json").status_code

    assert log_in("wrong") == 400
    assert log_in("wrong") == 400
    # Third attempt within a minute: refused before the password is even checked, so a
    # correct guess doesn't help an attacker who has used up their attempts.
    assert log_in(PASSWORD) == 429


def test_login_limit_does_not_block_browsing(api_client, small_limits, user):
    for _ in range(2):
        api_client.post("/api/auth/login/", {"username": "asha", "password": "x"}, format="json")

    # 2 of the 3 anonymous requests are used up, so browsing still works once more.
    assert statuses(api_client, 1) == [200]


# --- Why this changes on Day 9 -------------------------------------------------------------------


def test_counters_are_per_process_with_locmem_cache(small_limits):
    """Each process has its own LocMemCache, so it keeps its own throttle counters.

    Two gunicorn workers are two processes. Here, `worker_2` is a throttle that uses a second,
    separate LocMemCache, as a second process would. A client blocked by worker 1 is let in by
    worker 2: the real limit is (number of workers) x (configured limit). A shared cache (Redis,
    Day 9) fixes this.
    """

    class Worker2Throttle(AnonRateThrottle):
        cache = LocMemCache("worker-2", {})

    def view_with(throttle):
        class CitiesLike(APIView):
            permission_classes = [AllowAny]
            throttle_classes = [throttle]

            def get(self, request):
                return Response({"ok": True})

        return CitiesLike.as_view()

    worker_1, worker_2 = view_with(AnonRateThrottle), view_with(Worker2Throttle)
    request = APIRequestFactory().get

    assert [worker_1(request("/")).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert worker_2(request("/")).status_code == 200  # same client, fresh counter


# --- Client IP behind a proxy --------------------------------------------------------------------


def test_without_num_proxies_a_fake_forwarded_header_dodges_the_limit(api_client, small_limits):
    """The danger NUM_PROXIES prevents: with it unset, X-Forwarded-For decides the identity."""
    codes = [
        api_client.get("/api/cities/", HTTP_X_FORWARDED_FOR=f"1.2.3.{n}").status_code
        for n in range(5)
    ]

    assert codes == [200] * 5  # never throttled: each request claims a different IP


def test_with_num_proxies_only_the_proxys_address_counts(api_client, small_limits, settings):
    """With one proxy (like Render's), DRF uses the last address, the one the proxy added."""
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}

    codes = [
        # "<whatever the client wrote>, <real IP added by the proxy>"
        api_client.get("/api/cities/", HTTP_X_FORWARDED_FOR=f"1.2.3.{n}, 203.0.113.9").status_code
        for n in range(4)
    ]

    assert codes == [200, 200, 200, 429]
