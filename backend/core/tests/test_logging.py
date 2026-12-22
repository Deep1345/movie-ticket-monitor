"""Day 13: request ids and structured (JSON) logging. See core/logging.py."""

import json
import logging
import sys
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection
from django.http import HttpResponse
from django.test import RequestFactory

from catalog.tests.factories import ShowtimeFactory
from core.logging import (
    NO_REQUEST,
    JSONFormatter,
    TextFormatter,
    bind_request_id,
    get_request_id,
    new_request_id,
)
from core.middleware import QueryCountMiddleware, RequestIDMiddleware
from watchlists.tests.factories import SubscriptionFactory


def run_request(view=None, **headers):
    """Send one request through RequestIDMiddleware. Returns (response, request)."""
    request = RequestFactory().get("/api/movies/?city=pune", **headers)
    response = RequestIDMiddleware(view or (lambda r: HttpResponse("ok")))(request)
    return response, request


class TestRequestId:
    def test_each_request_gets_a_new_id_in_the_response_header(self):
        first, _ = run_request()
        second, _ = run_request()
        assert len(first["X-Request-ID"]) == 16
        assert first["X-Request-ID"] != second["X-Request-ID"]

    def test_a_valid_incoming_id_is_kept(self):
        response, _ = run_request(HTTP_X_REQUEST_ID="trace-from-proxy-42")
        assert response["X-Request-ID"] == "trace-from-proxy-42"

    @pytest.mark.parametrize(
        "bad", ["short", "x" * 65, "has space here", 'quote"s-and-more', "new\nline-injection"]
    )
    def test_an_unsafe_incoming_id_is_replaced(self, bad):
        response, _ = run_request(HTTP_X_REQUEST_ID=bad)
        assert response["X-Request-ID"] != bad
        assert len(response["X-Request-ID"]) == 16

    def test_every_log_line_during_the_request_carries_the_id(self, caplog):
        def view(request):
            logging.getLogger("catalog.anything").warning("inside the view")
            return HttpResponse("ok")

        with caplog.at_level(logging.INFO):
            response, _ = run_request(view)

        request_id = response["X-Request-ID"]
        assert [r.request_id for r in caplog.records] == [request_id, request_id]  # view + summary

    def test_the_id_is_gone_after_the_request(self):
        run_request()
        assert get_request_id() == NO_REQUEST

    def test_bind_request_id_nests_and_restores(self):
        with bind_request_id("outer-123456"):
            with bind_request_id("inner-123456"):
                assert get_request_id() == "inner-123456"
            assert get_request_id() == "outer-123456"
        assert get_request_id() == NO_REQUEST

    def test_new_request_id_with_a_prefix(self):
        assert new_request_id("cmd").startswith("cmd-")


class TestSummaryLine:
    def summary(self, caplog, status=200):
        with caplog.at_level(logging.INFO, logger="core.requests"):
            run_request(lambda r: HttpResponse(status=status))
        [record] = [r for r in caplog.records if r.name == "core.requests"]
        return record

    def test_one_line_with_method_path_status_and_time(self, caplog):
        record = self.summary(caplog)
        assert record.getMessage().startswith("GET /api/movies/?city=pune 200 in ")
        assert (record.method, record.path, record.status) == ("GET", "/api/movies/?city=pune", 200)
        assert record.duration_ms >= 0

    @pytest.mark.parametrize(
        ("status", "level"), [(200, logging.INFO), (404, logging.WARNING), (500, logging.ERROR)]
    )
    def test_level_follows_the_status(self, caplog, status, level):
        assert self.summary(caplog, status).levelno == level

    @pytest.mark.django_db
    def test_includes_the_query_count_in_development(self, caplog):
        def view(request):
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            return HttpResponse("ok")

        request = RequestFactory().get("/api/cities/")
        with caplog.at_level(logging.INFO, logger="core.requests"):
            RequestIDMiddleware(QueryCountMiddleware(view))(request)
        [record] = caplog.records
        assert record.queries == 1
        assert record.getMessage().endswith("(1 queries)")


class TestFormatters:
    def record(self, **extra):
        with bind_request_id("abc123def456"):
            record = logging.getLogger("alerts.services").makeRecord(
                "alerts.services", logging.INFO, __file__, 1, "saved %s", ("it",), None, extra=extra
            )
        return record

    def test_json_has_the_standard_fields_and_the_extras(self):
        line = JSONFormatter().format(self.record(event_keys=["k1"], showtime_id=7))
        data = json.loads(line)
        assert data["level"] == "INFO"
        assert data["logger"] == "alerts.services"
        assert data["message"] == "saved it"
        assert data["request_id"] == "abc123def456"
        assert data["event_keys"] == ["k1"]
        assert data["showtime_id"] == 7
        assert data["time"].endswith("+00:00")
        assert "\n" not in line  # exactly one line per record

    def test_json_includes_the_traceback(self):
        try:
            raise ValueError("boom")
        except ValueError:
            record = logging.getLogger("x").makeRecord(
                "x", logging.ERROR, __file__, 1, "failed", (), sys.exc_info()
            )
        data = json.loads(JSONFormatter().format(record))
        assert "ValueError: boom" in data["exception"]

    def test_json_turns_unknown_types_into_text(self):
        data = json.loads(JSONFormatter().format(self.record(price=Decimal("250.00"))))
        assert data["price"] == "250.00"

    def test_text_format_shows_the_request_id(self):
        formatter = TextFormatter("{levelname} {name} [{request_id}] {message}", style="{")
        assert formatter.format(self.record()) == "INFO alerts.services [abc123def456] saved it"


@pytest.mark.django_db
def test_simulate_change_has_a_log_id_on_its_record_change_line(caplog):
    """Day 13's Own-it in miniature: one id links the command's output to its log lines."""
    show = ShowtimeFactory()
    SubscriptionFactory(city=show.theatre.city)
    out = StringIO()

    with caplog.at_level(logging.INFO, logger="alerts.services"):
        call_command(
            "simulate_change",
            "--type",
            "sell_out",
            "--city",
            show.theatre.city.slug,
            "--showtime",
            str(show.id),
            stdout=out,
        )

    log_id = out.getvalue().split("Log id: ")[1].strip()
    [record] = [r for r in caplog.records if r.name == "alerts.services"]
    assert record.request_id == log_id
    assert log_id.startswith("cmd-")
    assert record.event_types == ["sold_out"]
    assert len(record.event_keys[0]) == 64
    assert record.notifications == 1
    assert (record.old_status, record.new_status) == ("available", "sold_out")
