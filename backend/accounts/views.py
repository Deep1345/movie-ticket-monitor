"""The auth API: get a CSRF cookie, register, log in, log out, and "who am I".

How a browser client uses it:
    1. GET  /api/auth/csrf/      -> sets the "csrftoken" cookie.
    2. POST /api/auth/login/     -> with header X-CSRFToken: <that cookie's value>.
                                    Sets the "sessionid" cookie. From now on the browser
                                    sends it automatically, and request.user is this user.
    3. GET  /api/auth/me/        -> the current user (401 if logged out).
    4. POST /api/auth/logout/    -> ends the session.
Every POST, PUT, PATCH or DELETE must send the X-CSRFToken header.
"""

from django.contrib.auth import login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from .authentication import SessionAuthenticationWith401
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


def check_csrf(request):
    """Reject the request with 403 unless it carries a valid CSRF token.

    Why we need this: DRF only checks CSRF for requests from users who are *already logged in*
    (inside SessionAuthentication). Register and login are called by logged-out users, so
    without this check another website could make your browser log in to *its* account
    ("login CSRF"). This runs exactly the same check DRF uses, and raises the same 403 error.
    """
    SessionAuthenticationWith401().enforce_csrf(request)


class CsrfView(APIView):
    """GET /api/auth/csrf/ — sets the CSRF cookie. Call this once before the first POST."""

    permission_classes = [AllowAny]

    @extend_schema(
        responses={200: OpenApiResponse(description="The csrftoken cookie is set.")},
        summary="Set the CSRF cookie",
    )
    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        # ensure_csrf_cookie makes Django send the "csrftoken" cookie with this response.
        # The client copies its value into the X-CSRFToken header on every POST.
        return Response({"detail": "CSRF cookie set."})


class RegisterView(APIView):
    """POST /api/auth/register/ — create an account, and log in as it."""

    permission_classes = [AllowAny]

    @extend_schema(
        request=RegisterSerializer,
        responses={201: UserSerializer},
        summary="Create an account (and log in)",
    )
    def post(self, request):
        check_csrf(request)
        serializer = RegisterSerializer(data=request.data)
        # raise_exception=True: invalid data stops here with a 400 listing each field's errors.
        serializer.is_valid(raise_exception=True)
        user = serializer.save()  # calls RegisterSerializer.create()
        # Log the new user straight in, so the UI doesn't need a second request.
        login(request, user)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """POST /api/auth/login/ — check the username and password and start a session.

    Rate-limited per IP address by the "login" scope (5 per minute by default), on top of the
    normal anonymous limit, to slow down password guessing.
    """

    permission_classes = [AllowAny]
    # Setting throttle_classes replaces the project defaults, so list the anonymous one again.
    # ScopedRateThrottle uses the rate named by throttle_scope in DEFAULT_THROTTLE_RATES.
    throttle_classes = [AnonRateThrottle, ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        request=LoginSerializer,
        responses={200: UserSerializer},
        summary="Log in",
    )
    def post(self, request):
        check_csrf(request)
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        # login() stores the user's id in the session and sends the "sessionid" cookie.
        # It also switches to a brand-new session id and CSRF token, so an id an attacker
        # may have planted before login becomes useless ("session fixation").
        login(request, user)
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    """POST /api/auth/logout/ — end the session. Safe to call when already logged out.

    POST, not GET: logging out changes state, and GET requests must never change state
    (a link or an <img> tag on another site could otherwise log you out).
    """

    permission_classes = [AllowAny]

    @extend_schema(
        request=None,
        responses={204: OpenApiResponse(description="Logged out.")},
        summary="Log out",
    )
    def post(self, request):
        check_csrf(request)
        # logout() deletes the session data on the server and clears request.user.
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """GET /api/auth/me/ — the logged-in user. 401 when logged out."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: UserSerializer}, summary="The current user")
    def get(self, request):
        return Response(UserSerializer(request.user).data)
