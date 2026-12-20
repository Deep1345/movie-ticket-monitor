"""Serving the built React app from Django (used in production, see settings.FRONTEND_DIST)."""

from django.conf import settings
from django.http import HttpResponse, HttpResponseNotFound
from django.views.decorators.http import require_safe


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
