"""Root URL configuration.

The backend is API-first: it serves JSON under /api/ and the Django admin.
Apart from the admin and the Swagger UI docs page, it renders no HTML. In production it also
hands out the built React app (one static index.html) for every other page URL.
"""

from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.health import HealthView
from core.views import frontend_app

# Error pages for URLs that no view handles: JSON for /api/..., Django's usual pages otherwise.
handler404 = "core.views.not_found"
handler500 = "core.views.server_error"

urlpatterns = [
    path("admin/", admin.site.urls),
    # The catalogue API: /api/cities/, /api/movies/, /api/theatres/, /api/showtimes/
    path("api/", include("catalog.urls")),
    # The auth API: /api/auth/csrf/, register/, login/, logout/, me/
    path("api/", include("accounts.urls")),
    # The watchlists API: /api/watchlists/ and /api/watchlists/{id}/ (logged-in users only)
    path("api/", include("watchlists.urls")),
    # Alerts: /api/notifications/ (and its actions) and /api/telegram/ (linking, webhook)
    path("api/", include("alerts.urls")),
    # The theatre manager API (Day 14b): /api/manage/...
    path("api/", include("theatre_managers.urls")),
    # Health check for Render and uptime monitors: 200 if PostgreSQL (and Redis) answer, else 503.
    path("api/health/", HealthView.as_view(), name="health"),
    # The OpenAPI schema: a machine-readable description of every endpoint (YAML by default,
    # JSON with ?format=json). Tools like Swagger UI and client generators read it.
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    # Swagger UI: an interactive web page, built from the schema above, to read and try the API.
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    # Everything else is a page of the React app (/, /cities/mumbai, /login, ...). The pattern
    # skips anything starting with api, admin or static, so an unknown /api/... URL still gets
    # the API's JSON 404 instead of a web page. Must stay last: Django tries patterns in order.
    re_path(r"^(?!(?:api|admin|static)(?:/|$)).*$", frontend_app, name="frontend"),
]
