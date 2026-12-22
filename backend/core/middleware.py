"""Middleware that wraps every request.

RequestIDMiddleware (always on, Day 13)
    Gives each request an id, returns it in the X-Request-ID response header, tags every log
    line written during the request with it (core/logging.py), and logs one summary line:

        INFO core.requests [3f9c0a7e5b2d4c18] GET /api/movies/ 200 in 4.2 ms (2 queries)

    When a user reports a problem, the id in their browser (DevTools -> Network -> the request
    -> Response headers) finds every log line of that request.

QueryCountMiddleware (development only, Day 5)
    Counts and times the SQL queries of every request, adds an X-Query-Count header (see it in
    DevTools), and hands the numbers to the summary line above. If one request runs more than
    SUSPICIOUS_QUERY_COUNT queries, it also logs a WARNING: the classic sign of the "N+1
    queries" problem (one query for a list, then one more per row).
"""

import logging
import time

from django.db import connection

from core.logging import VALID_REQUEST_ID, bind_request_id, new_request_id

logger = logging.getLogger("core.queries")
request_logger = logging.getLogger("core.requests")


class RequestIDMiddleware:
    """Request id and one summary log line per request. First in MIDDLEWARE, so it wraps all."""

    HEADER = "X-Request-ID"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Reuse an id given by whoever called us (a proxy, or another of our services) so one
        # id follows the request across systems; otherwise make one. Never trust it blindly.
        incoming = request.headers.get(self.HEADER, "")
        request_id = incoming if VALID_REQUEST_ID.match(incoming) else new_request_id()
        request.request_id = request_id

        start = time.perf_counter()
        with bind_request_id(request_id):
            response = self.get_response(request)
            duration_ms = (time.perf_counter() - start) * 1000
            self.log(request, response, duration_ms)
        response[self.HEADER] = request_id
        return response

    def log(self, request, response, duration_ms):
        queries = getattr(request, "query_count", None)
        extra = {
            "method": request.method,
            "path": request.get_full_path(),
            "status": response.status_code,
            "duration_ms": round(duration_ms, 1),
        }
        message = "%s %s %s in %.1f ms"
        args = [request.method, extra["path"], response.status_code, duration_ms]
        if queries is not None:  # only in development, from QueryCountMiddleware
            extra["queries"] = queries
            message += " (%d queries)"
            args.append(queries)
        # 5xx are our bugs: ERROR. 4xx are the client's mistakes: worth a WARNING. Else INFO.
        level = (
            logging.ERROR
            if response.status_code >= 500
            else (logging.WARNING if response.status_code >= 400 else logging.INFO)
        )
        request_logger.log(level, message, *args, extra=extra)


SUSPICIOUS_QUERY_COUNT = 10


class QueryCounter:
    """Counts and times queries. Django calls it around every SQL statement on a connection.

    Django's connection.execute_wrapper(wrapper) runs `wrapper(execute, sql, params, many,
    context)` for each query. The wrapper must call `execute(...)` itself to actually run the
    query, which lets us measure the time it takes and count it.
    """

    def __init__(self):
        self.count = 0
        self.duration = 0.0  # seconds

    def __call__(self, execute, sql, params, many, context):
        start = time.perf_counter()
        try:
            return execute(sql, params, many, context)
        finally:
            # `finally` so a query that raises an error is still counted.
            self.duration += time.perf_counter() - start
            self.count += 1


class QueryCountMiddleware:
    """Wraps each request, counting the SQL queries it runs.

    A Django middleware is a class that receives `get_response` (the rest of the stack: other
    middleware and then the view) once, and is then called with each request.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        counter = QueryCounter()
        # Every query on the default database inside this `with` block goes through `counter`.
        with connection.execute_wrapper(counter):
            response = self.get_response(request)

        response["X-Query-Count"] = str(counter.count)
        # Read by RequestIDMiddleware for its one summary line per request.
        request.query_count = counter.count

        if counter.count > SUSPICIOUS_QUERY_COUNT:
            logger.warning(
                "%s %s %s | %d queries in %.1f ms | possible N+1: look for a missing "
                "select_related",
                request.method,
                request.get_full_path(),
                response.status_code,
                counter.count,
                counter.duration * 1000,
            )
        return response
