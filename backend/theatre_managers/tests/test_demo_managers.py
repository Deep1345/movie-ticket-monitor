"""Day 14b: manage.py create_demo_managers."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from accounts.models import User
from accounts.tests.factories import UserFactory
from catalog.tests.factories import TheatreFactory
from theatre_managers.models import TheatreManager

pytestmark = pytest.mark.django_db
PASSWORD = "Demo-Manager-Pass-91"


@pytest.fixture
def theatres():
    """The seed theatres the demo managers use (only Mumbai's and Delhi's exist here)."""
    return {
        external_id: TheatreFactory(external_id=external_id)
        for external_id in ("theatre-mumbai-1", "theatre-mumbai-4", "theatre-delhi-1")
    }


def run(*args):
    out = StringIO()
    call_command("create_demo_managers", *args, stdout=out)
    return out.getvalue()


def test_creates_managers_for_the_theatres_that_exist(theatres, monkeypatch):
    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", PASSWORD)
    output = run()

    mumbai = User.objects.get(username="mumbai.manager")
    assert mumbai.check_password(PASSWORD)
    assert mumbai.first_name == "Rohan"
    assert {r.theatre.external_id for r in mumbai.theatre_roles.all()} == {
        "theatre-mumbai-1",
        "theatre-mumbai-4",
    }
    assert User.objects.filter(username="delhi.manager").exists()
    assert "Skipped chennai.manager: none of its theatres exist here." in output
    assert PASSWORD not in output  # the password is never printed


def test_running_again_resets_the_password_and_the_theatres(theatres, monkeypatch):
    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", PASSWORD)
    run()
    mumbai = User.objects.get(username="mumbai.manager")
    TheatreManager.objects.create(user=mumbai, theatre=theatres["theatre-delhi-1"])

    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", "Another-Pass-Word-77")
    run()

    mumbai.refresh_from_db()
    assert mumbai.check_password("Another-Pass-Word-77")
    assert mumbai.theatre_roles.count() == 2  # the extra Delhi theatre was taken away
    assert User.objects.filter(username="mumbai.manager").count() == 1


def test_never_takes_over_a_normal_user_with_the_same_name(theatres, monkeypatch):
    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", PASSWORD)
    someone = UserFactory(username="mumbai.manager")

    output = run()

    assert "Skipped mumbai.manager: a normal user already has that name." in output
    someone.refresh_from_db()
    assert not someone.check_password(PASSWORD)
    assert not someone.theatre_roles.exists()


def test_needs_the_password_variable(theatres, monkeypatch):
    monkeypatch.delenv("DEMO_MANAGER_PASSWORD", raising=False)
    with pytest.raises(CommandError, match="DEMO_MANAGER_PASSWORD"):
        run()


def test_refuses_a_weak_password(theatres, monkeypatch):
    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", "12345678")
    with pytest.raises(CommandError, match="too weak"):
        run()
    assert not User.objects.exists()


def test_remove_deletes_only_demo_managers(theatres, monkeypatch):
    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", PASSWORD)
    run()
    normal = UserFactory(username="chennai.manager")  # same name style, but not a manager

    assert "Removed 2 demo manager(s)." in run("--remove")
    assert list(User.objects.values_list("username", flat=True)) == [normal.username]
