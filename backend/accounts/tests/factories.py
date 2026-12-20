"""factory_boy factory for users. See catalog/tests/factories.py for how factories work."""

import factory

from accounts.models import User

# Every factory-made user has this password, so tests can log in with it.
DEFAULT_PASSWORD = "Str0ng-Passw0rd!"


class UserFactory(factory.django.DjangoModelFactory):
    """A normal, active user: UserFactory(username="asha") can log in with DEFAULT_PASSWORD."""

    class Meta:
        model = User

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda user: f"{user.username}@example.com")
    # Password() stores a proper hash (like create_user does), never the plain text.
    password = factory.django.Password(DEFAULT_PASSWORD)
