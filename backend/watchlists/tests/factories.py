"""factory_boy factory for watchlists. See catalog/tests/factories.py for how factories work."""

import factory

from accounts.tests.factories import UserFactory
from catalog.tests.factories import CityFactory
from watchlists.models import Subscription


class SubscriptionFactory(factory.django.DjangoModelFactory):
    """A watchlist for a whole city: any movie, theatre, format and date, every event type.

    Pass more to narrow it, e.g. SubscriptionFactory(user=asha, city=chennai, format="IMAX_2D").
    """

    class Meta:
        model = Subscription

    user = factory.SubFactory(UserFactory)
    city = factory.SubFactory(CityFactory)
