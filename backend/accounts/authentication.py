"""How the API works out who is making a request.

We use Django's session cookie (set at login), through DRF's SessionAuthentication, with one
small change so that "not logged in" returns HTTP 401 instead of 403.

Why that change is needed: HTTP says a 401 response must include a WWW-Authenticate header
telling the client how to authenticate. DRF only returns 401 if the authentication class
provides such a header. SessionAuthentication doesn't (there is no standard value for "log in
with a cookie"), so out of the box DRF answers 403 for everything.

Status codes, as our API contract uses them:
    401 Unauthorized -> you are not logged in.
    403 Forbidden    -> you are logged in (or the request is otherwise identified) but not
                        allowed to do this, e.g. a CSRF check failed or you are not staff.
"""

from rest_framework.authentication import SessionAuthentication


class SessionAuthenticationWith401(SessionAuthentication):
    """SessionAuthentication that makes DRF answer 401 (not 403) to logged-out requests."""

    def authenticate_header(self, request):
        """The value of the WWW-Authenticate header on 401 responses.

        "Session" is not an official scheme. It simply tells the client "log in to get a
        session". Returning any value here is what lets DRF use 401.
        """
        return 'Session realm="api"'
