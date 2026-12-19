"""Tests for QueryCountMiddleware (core/middleware.py)."""

import logging

import pytest
from django.db import connection
from django.http import HttpResponse
from django.test import RequestFactory

from core.middleware import SUSPICIOUS_QUERY_COUNT, QueryCountMiddleware

pytestmark = pytest.mark.django_db


def view_running(number_of_queries):
    """A fake view (the "get_response" the middleware wraps) that runs N trivial queries."""

    def get_response(request):
        with connection.cursor() as cursor:
            for _ in range(number_of_queries):
                cursor.execute("SELECT 1")
        return HttpResponse("ok")

    return get_response


def test_counts_queries_and_adds_a_header():
    middleware = QueryCountMiddleware(view_running(3))

    response = middleware(RequestFactory().get("/api/movies/"))

    assert response["X-Query-Count"] == "3"


def test_logs_one_line_per_request(caplog):
    """caplog is a pytest fixture that captures log records during the test."""
    middleware = QueryCountMiddleware(view_running(2))

    with caplog.at_level(logging.INFO, logger="core.queries"):
        middleware(RequestFactory().get("/api/movies/?city=pune"))

    [record] = caplog.records
    assert record.levelno == logging.INFO
    assert record.getMessage().startswith("GET /api/movies/?city=pune 200 | 2 queries in ")


def test_warns_about_possible_n_plus_one(caplog):
    middleware = QueryCountMiddleware(view_running(SUSPICIOUS_QUERY_COUNT + 1))

    with caplog.at_level(logging.INFO, logger="core.queries"):
        middleware(RequestFactory().get("/api/showtimes/"))

    [record] = caplog.records
    assert record.levelno == logging.WARNING
    assert "possible N+1" in record.getMessage()


def test_queries_outside_the_request_are_not_counted():
    """The wrapper is removed when the request ends, so later queries don't leak into it."""
    middleware = QueryCountMiddleware(view_running(1))
    response = middleware(RequestFactory().get("/"))

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")

    assert response["X-Query-Count"] == "1"
