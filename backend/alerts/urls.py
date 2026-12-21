"""URLs for the notifications API. config/urls.py mounts these under /api/.

notifications -> /api/notifications/, unread-count/, read-all/, {id}/read/
"""

from rest_framework.routers import SimpleRouter

from .views import NotificationViewSet

router = SimpleRouter()
router.register("notifications", NotificationViewSet, basename="notification")

urlpatterns = router.urls
