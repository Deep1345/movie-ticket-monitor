"""URLs for the watchlists API. config/urls.py mounts these under /api/.

watchlists -> /api/watchlists/ and /api/watchlists/{id}/
"""

from rest_framework.routers import SimpleRouter

from .views import SubscriptionViewSet

router = SimpleRouter()
router.register("watchlists", SubscriptionViewSet, basename="watchlist")

urlpatterns = router.urls
