"""Development helper: count and time the SQL queries of every request.

For each request it logs one line, for example:

    GET /api/showtimes/?city=delhi 200 | 2 queries in 3.1 ms

and adds the same count to the response as an `X-Query-Count` header, so you can also see it
in the browser's DevTools (Network tab -> a request -> Headers).

If a single request runs more than SUSPICIOUS_QUERY_COUNT queries, the line is logged as a
WARNING with a hint, because that is the classic sign of the "N+1 queries" problem: one query
for a list, then one more query per row.

settings.py only installs this middleware when DEBUG is True. It is a learning and debugging
aid, not something to run in production.
"""

import logging
import time

from django.db import connection

logger = logging.getLogger("core.queries")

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

        message = "%s %s %s | %d queries in %.1f ms"
        args = (
            request.method,
            request.get_full_path(),
            response.status_code,
            counter.count,
            counter.duration * 1000,
        )
        if counter.count > SUSPICIOUS_QUERY_COUNT:
            logger.warning(message + " | possible N+1: look for a missing select_related", *args)
        else:
            logger.info(message, *args)
        return response
