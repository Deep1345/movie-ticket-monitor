"""Serializers for the auth API: they validate incoming JSON and shape outgoing JSON."""

from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    """The logged-in user, as returned by register, login and me. Never includes the password.

    first_name is "" when the user didn't give one.
    """

    # True if the user manages at least one theatre (theatre_managers app): the UI then shows
    # the "Manage" page.
    is_theatre_manager = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "is_theatre_manager"]

    def get_is_theatre_manager(self, user) -> bool:
        return user.theatre_roles.exists()


class RegisterSerializer(serializers.ModelSerializer):
    """Input for POST /api/auth/register/: {"username", "email", "password", "first_name"}.

    email and first_name are optional. ModelSerializer copies the rules from the model:
    AbstractUser.first_name has blank=True and max_length=150, so it may be left out or empty,
    and a longer name is rejected with a field error.

    ModelSerializer already checks that the username is valid and not taken (the model has
    unique=True on username). We add Django's password rules on top.
    """

    # write_only: accepted in the request, never sent back in a response.
    # style={"input_type": "password"} only affects how Swagger UI shows the field.
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ["username", "email", "password", "first_name"]

    def validate(self, attrs):
        """Check the password against settings.AUTH_PASSWORD_VALIDATORS.

        The validators are: minimum length, not too similar to the username/email, not a
        common password, and not entirely numeric. They live in Django, not DRF, so we call
        them here and convert Django's error into a DRF error on the "password" field.
        """
        # An unsaved User, so the "too similar to your username" rule can compare against it.
        candidate = User(username=attrs.get("username"), email=attrs.get("email", ""))
        try:
            password_validation.validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": list(error.messages)}) from error
        return attrs

    def create(self, validated_data):
        """create_user() hashes the password. Never use User.objects.create() for users."""
        return User.objects.create_user(**validated_data)


class LoginSerializer(serializers.Serializer):
    """Input for POST /api/auth/login/: {"username", "password"}.

    A plain Serializer (not a ModelSerializer), because login doesn't create or update a row.
    """

    username = serializers.CharField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        """Check the username and password. On success, the user is put in attrs["user"].

        authenticate() returns the user if the credentials are right and the account is
        active, else None. The error message deliberately doesn't say *which* part was wrong,
        so the API doesn't reveal which usernames exist.
        """
        user = authenticate(
            request=self.context.get("request"),
            username=attrs["username"],
            password=attrs["password"],
        )
        if user is None:
            raise serializers.ValidationError("Invalid username or password.")
        attrs["user"] = user
        return attrs
