"""Project-wide views: the built React app, and JSON error pages for /api/ URLs."""

from django.conf import settings
from django.http import HttpResponse, HttpResponseNotFound, JsonResponse
from django.views import defaults
from django.views.decorators.http import require_safe

from core.exceptions import SERVER_ERROR_MESSAGE, error_body


def is_api_request(request):
    """True for URLs under /api/, whose clients expect JSON, never an HTML page."""
    return request.path.startswith("/api/")


def not_found(request, exception):
    """Django's 404 page (handler404 in urls.py), for URLs that match no route at all.

    API views never get here: DRF's exception handler formats their 404s. This covers typos like
    /api/citys/, which no view handles. Only used when DEBUG is False.
    """
    if is_api_request(request):
        return JsonResponse(error_body("not_found", "Not found."), status=404)
    return defaults.page_not_found(request, exception)


def server_error(request):
    """Django's 500 page (handler500 in urls.py), for crashes outside DRF views (e.g. middleware).

    Django logs the traceback itself (logger "django.request") before calling this.
    """
    if is_api_request(request):
        return JsonResponse(error_body("server_error", SERVER_ERROR_MESSAGE), status=500)
    return defaults.server_error(request)


@require_safe  # GET and HEAD only
def frontend_app(request):
    """Return the React app's index.html for any page URL, like /cities/mumbai.

    The React app is a "single-page app": the browser always loads the same index.html, and
    React Router then reads the URL and shows the right page. So the server must answer every
    page URL with that one file. (API, admin and static URLs never reach this view; see urls.py.)
    """
    index = settings.FRONTEND_DIST / "index.html"
    if not index.is_file():
        return HttpResponseNotFound(
            "The UI is not built. Run `npm run build` in frontend/, "
            "or use the Vite dev server (npm run dev) on port 5173.",
            content_type="text/plain",
        )
    # no-cache: browsers must check for a new index.html on every visit, so they pick up a new
    # deploy at once (the hashed files it points to can be cached forever).
    response = HttpResponse(index.read_bytes(), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response
