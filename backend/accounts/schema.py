"""Teach drf-spectacular (the API docs generator) about our authentication class.

drf-spectacular knows DRF's built-in SessionAuthentication, but not our subclass
SessionAuthenticationWith401. Without this extension it can't describe how the API
authenticates, and `spectacular --fail-on-warn` (run in the tests) fails.

The extension reuses drf-spectacular's own description of session auth ("send the sessionid
cookie"), just pointed at our class. AccountsConfig.ready() imports this module so the
extension is registered when Django starts.
"""

from drf_spectacular.authentication import SessionScheme


class SessionWith401Scheme(SessionScheme):
    """Document SessionAuthenticationWith401 exactly like normal session (cookie) auth."""

    target_class = "accounts.authentication.SessionAuthenticationWith401"
