"""One error format for the whole API.

Every error response from /api/ has the same shape, whatever went wrong:

    {
      "error": {
        "code": "validation_error",          <- stable, for programs: switch on this
        "message": "Some fields are invalid.", <- one sentence, for people
        "fields": {"password": ["This password is too short."]}  <- per field; {} if none
      }
    }

DRF calls `api_exception_handler` (set as EXCEPTION_HANDLER in settings.REST_FRAMEWORK) whenever a
view raises an exception. Without it, each kind of error has its own shape: {"detail": "..."},
{"field": ["..."]}, {"non_field_errors": [...]}, or an HTML page for crashes.

Codes you can get: validation_error, parse_error, not_authenticated, authentication_failed,
permission_denied, not_found, method_not_allowed, not_acceptable, unsupported_media_type,
throttled, server_error.
"""

import logging

from django.conf import settings
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("core.exceptions")

SERVER_ERROR_MESSAGE = "Something went wrong on our side. Please try again later."


def error_body(code, message, fields=None):
    """Build the standard error dictionary. Used by the handler and the JSON 404/500 views."""
    return {"error": {"code": code, "message": message, "fields": fields or {}}}


def api_exception_handler(exc, context):
    """Turn any exception raised in an API view into a response in the standard format."""
    # DRF's own handler does the hard part: it picks the status code, adds headers like
    # Retry-After (429) and WWW-Authenticate (401), and converts Django's Http404 and
    # PermissionDenied into DRF's NotFound / PermissionDenied. It returns None for anything it
    # doesn't recognise, which means a bug: an unexpected crash.
    response = drf_exception_handler(exc, context)

    if response is None:
        if settings.DEBUG:
            return None  # let Django show its detailed debug page while developing
        # Log the full traceback for us; tell the client nothing about the internals.
        logger.error("Unhandled error in %s", context["view"].__class__.__name__, exc_info=exc)
        return Response(
            error_body("server_error", SERVER_ERROR_MESSAGE),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, exceptions.ValidationError):
        response.data = validation_error_body(exc.detail)
    else:
        response.data = error_body(error_code(exc), str(response.data.get("detail", "")))
    return response


def error_code(exc):
    """The machine-readable code for a non-validation error, e.g. "not_authenticated"."""
    if isinstance(exc, Http404):
        return "not_found"
    if isinstance(exc, DjangoPermissionDenied):
        return "permission_denied"
    # DRF exceptions carry a code: exc.detail.code is set when raised with a specific code,
    # otherwise the class default (NotAuthenticated -> "not_authenticated", ...) applies.
    return getattr(exc.detail, "code", None) or exc.default_code


def validation_error_body(detail):
    """Standard body for a 400 validation error.

    DRF gives validation errors in one of two shapes:
    - a dict, {"field": ["msg"], "non_field_errors": ["msg"]}, from a serializer or filter;
    - a list, ["msg"], from `raise ValidationError("msg")` outside a serializer.
    Errors not tied to one field (like "Invalid username or password.") become the message.
    """
    if isinstance(detail, dict):
        fields = dict(detail)
        general = fields.pop(api_settings.NON_FIELD_ERRORS_KEY, [])
    else:
        fields, general = {}, detail

    message = " ".join(str(item) for item in general) or "Some fields are invalid."
    return error_body("validation_error", message, fields)
