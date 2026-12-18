"""Root URL configuration.

The backend is API-first: it serves JSON under /api/ and the Django admin.
Apart from the admin and the Swagger UI docs page, it renders no HTML.
"""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    # The catalogue API: /api/cities/, /api/movies/, /api/theatres/, /api/showtimes/
    path("api/", include("catalog.urls")),
    # The auth API: /api/auth/csrf/, register/, login/, logout/, me/
    path("api/", include("accounts.urls")),
    # The OpenAPI schema: a machine-readable description of every endpoint (YAML by default,
    # JSON with ?format=json). Tools like Swagger UI and client generators read it.
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    # Swagger UI: an interactive web page, built from the schema above, to read and try the API.
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
