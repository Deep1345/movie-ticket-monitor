"""URLs for the catalogue API. config/urls.py mounts these under /api/.

A router creates the URLs for each viewset automatically:
    cities   -> /api/cities/
    movies   -> /api/movies/ and /api/movies/{id}/
    theatres -> /api/theatres/ and /api/theatres/{id}/
    showtimes -> /api/showtimes/
"""

from rest_framework.routers import SimpleRouter

from .views import CityViewSet, MovieViewSet, ShowtimeViewSet, TheatreViewSet

# SimpleRouter, not DefaultRouter: DefaultRouter also adds an "API root" page at /api/, and
# each app having its own root page would clash once more apps add their own routers.
router = SimpleRouter()
router.register("cities", CityViewSet, basename="city")
router.register("movies", MovieViewSet, basename="movie")
router.register("theatres", TheatreViewSet, basename="theatre")
router.register("showtimes", ShowtimeViewSet, basename="showtime")

urlpatterns = router.urls
