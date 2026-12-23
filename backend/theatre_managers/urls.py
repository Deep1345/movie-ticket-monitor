"""URLs for the theatre manager API. config/urls.py mounts these under /api/."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import ManagedShowtimeViewSet, ManagedTheatreList, ManagerMovieList

router = SimpleRouter()
router.register("manage/showtimes", ManagedShowtimeViewSet, basename="manage-showtime")

urlpatterns = [
    path("manage/theatres/", ManagedTheatreList.as_view(), name="manage-theatres"),
    path("manage/movies/", ManagerMovieList.as_view(), name="manage-movies"),
    *router.urls,
]
