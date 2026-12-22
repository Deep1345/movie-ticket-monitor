"""The Telegram API: link your account, and the webhook Telegram calls.

    GET  /api/telegram/              is Telegram available, and is your account linked?
    POST /api/telegram/connect/      a one-time t.me link to open (valid for 15 minutes)
    POST /api/telegram/disconnect/   stop Telegram alerts for your account
    POST /api/telegram/webhook/      called by Telegram itself, never by the website

All the work happens in alerts/delivery.py; these views only translate HTTP to and from it.
"""

import hmac

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import delivery, telegram
from .models import TelegramLink


class TelegramUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "telegram_unavailable"
    default_detail = "Telegram alerts aren't set up on this server."


class TelegramStatusSerializer(serializers.Serializer):
    enabled = serializers.BooleanField(help_text="False when the server has no Telegram bot.")
    linked = serializers.BooleanField()
    linked_at = serializers.DateTimeField(allow_null=True)
    bot_username = serializers.CharField(allow_blank=True)


class TelegramConnectSerializer(serializers.Serializer):
    url = serializers.URLField(help_text="Open this; pressing Start in Telegram links the account.")
    expires_at = serializers.DateTimeField()


def status_of(user):
    link = TelegramLink.objects.filter(user=user, is_active=True).first()
    return {
        "enabled": telegram.is_configured() and bool(settings.TELEGRAM_BOT_USERNAME),
        "linked": link is not None,
        "linked_at": link.linked_at if link else None,
        "bot_username": settings.TELEGRAM_BOT_USERNAME,
    }


class TelegramStatusView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Your Telegram connection", responses=TelegramStatusSerializer)
    def get(self, request):
        return Response(TelegramStatusSerializer(status_of(request.user)).data)


class TelegramConnectView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Start linking Telegram", request=None, responses=TelegramConnectSerializer
    )
    def post(self, request):
        try:
            url, expires_at = delivery.start_linking(request.user)
        except delivery.TelegramNotConfigured:
            raise TelegramUnavailable from None
        return Response(TelegramConnectSerializer({"url": url, "expires_at": expires_at}).data)


class TelegramDisconnectView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Disconnect Telegram", request=None, responses=TelegramStatusSerializer)
    def post(self, request):
        delivery.disconnect(request.user)
        return Response(TelegramStatusSerializer(status_of(request.user)).data)


@extend_schema(exclude=True)  # for Telegram only, so it isn't in the public API docs
class TelegramWebhookView(APIView):
    """Telegram POSTs every update for our bot here (set up with manage.py telegram_webhook).

    No login, no CSRF and no throttle: the caller is Telegram, not a browser. Instead, every
    call must carry the secret we gave Telegram, in the X-Telegram-Bot-Api-Secret-Token header.
    Anyone else gets 403.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def post(self, request):
        expected = settings.TELEGRAM_WEBHOOK_SECRET
        given = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        # compare_digest takes the same time whatever the input, so an attacker can't guess
        # the secret one character at a time by measuring how fast we say no.
        if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
            raise PermissionDenied("Invalid webhook secret.")
        if isinstance(request.data, dict):
            delivery.handle_update(request.data)
        # Always 200 for a genuine call: anything else makes Telegram resend the same update.
        return Response({"ok": True})
