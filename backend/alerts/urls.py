"""URLs for alerts. config/urls.py mounts these under /api/.

notifications -> /api/notifications/, unread-count/, read-all/, {id}/read/
telegram      -> /api/telegram/, connect/, disconnect/, webhook/
"""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .telegram_views import (
    TelegramConnectView,
    TelegramDisconnectView,
    TelegramStatusView,
    TelegramWebhookView,
)
from .views import NotificationViewSet

router = SimpleRouter()
router.register("notifications", NotificationViewSet, basename="notification")

urlpatterns = [
    *router.urls,
    path("telegram/", TelegramStatusView.as_view(), name="telegram-status"),
    path("telegram/connect/", TelegramConnectView.as_view(), name="telegram-connect"),
    path("telegram/disconnect/", TelegramDisconnectView.as_view(), name="telegram-disconnect"),
    path("telegram/webhook/", TelegramWebhookView.as_view(), name="telegram-webhook"),
]
