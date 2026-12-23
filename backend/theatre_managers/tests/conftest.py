"""Shared setup for the theatre manager tests."""

import pytest

from accounts.tests.factories import UserFactory
from catalog.tests.factories import ShowtimeFactory, TheatreFactory
from theatre_managers.models import TheatreManager
from watchlists.tests.factories import SubscriptionFactory


@pytest.fixture
def theatre():
    return TheatreFactory(name="PVR Dynamix", city__name="Mumbai")


@pytest.fixture
def manager(theatre):
    user = UserFactory(username="rohan")
    TheatreManager.objects.create(user=user, theatre=theatre)
    return user


@pytest.fixture
def client(api_client, manager):
    """An API client logged in as the manager."""
    api_client.force_login(manager)
    return api_client


@pytest.fixture
def show(theatre):
    """Tomorrow 7:45 pm, available, 80 seats, on Screen 1."""
    return ShowtimeFactory(theatre=theatre, seats_left=80, screen_name="Screen 1")


@pytest.fixture
def watcher(theatre):
    """A normal user watching every show in the theatre's city."""
    user = UserFactory(username="meera")
    SubscriptionFactory(user=user, city=theatre.city)
    return user
