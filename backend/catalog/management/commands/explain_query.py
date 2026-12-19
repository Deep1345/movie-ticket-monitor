"""`python manage.py explain_query`: show how PostgreSQL runs the main showtime list query.

Examples:
    python manage.py explain_query                      # first page of a movie's upcoming shows
    python manage.py explain_query --movie 2 --city bengaluru
    python manage.py explain_query --theatre 6 --date 2026-12-20
    python manage.py explain_query --compare            # with, then without, the Day 1 indexes
    python manage.py explain_query --without-index --drop-index catalog_showtime_movie_id_b429db24
    python manage.py explain_query --no-analyze         # estimates only, don't run the query

Dropped indexes are only gone for the duration of the command: the drop happens inside a
transaction that is rolled back (see catalog/query_plans.py). Development databases only.
See docs/daily/day-05.md for how to read the output.
"""

from django.core.management.base import BaseCommand, CommandError

from catalog.models import Movie
from catalog.query_plans import (
    DAY1_INDEXES,
    explain,
    indexes_dropped,
    showtime_index_names,
    showtime_list_queryset,
)


class Command(BaseCommand):
    help = "Print PostgreSQL's EXPLAIN ANALYZE for the /api/showtimes/ list query."

    def add_arguments(self, parser):
        """Declare the command-line options (shown by `explain_query --help`)."""
        parser.add_argument("--movie", type=int, help="Filter by movie id (like ?movie=).")
        parser.add_argument("--theatre", type=int, help="Filter by theatre id (like ?theatre=).")
        parser.add_argument("--city", help="Filter by city slug (like ?city=).")
        parser.add_argument("--date", help="Filter by show date, YYYY-MM-DD (like ?date=).")
        parser.add_argument(
            "--without-index",
            action="store_true",
            help=f"Drop the Day 1 indexes for this run: {', '.join(DAY1_INDEXES)}.",
        )
        parser.add_argument(
            "--drop-index",
            action="append",
            default=[],
            metavar="NAME",
            help="Also drop this index for this run (repeatable). See the list printed below.",
        )
        parser.add_argument(
            "--compare",
            action="store_true",
            help="Print the plan with the indexes, then without the Day 1 indexes.",
        )
        parser.add_argument(
            "--no-analyze",
            action="store_true",
            help="Plain EXPLAIN: show the planner's estimates without running the query.",
        )

    def handle(self, *args, **options):
        """Build the query, then print its plan once or twice (for --compare)."""
        filters = self.filters_from(options)
        try:
            queryset = showtime_list_queryset(**filters)
        except ValueError as error:
            raise CommandError(error) from error

        analyze = not options["no_analyze"]
        extra_drops = options["drop_index"]

        self.stdout.write(self.style.MIGRATE_HEADING("Query: GET /api/showtimes/ (first page)"))
        self.stdout.write(f"Filters: {filters}")
        self.stdout.write(f"Indexes on the showtime table: {', '.join(showtime_index_names())}")
        self.stdout.write(f"\nSQL:\n{queryset.query}\n")

        if options["compare"]:
            self.print_plan(queryset, analyze, drop=extra_drops, title="WITH the Day 1 indexes")
            self.print_plan(
                queryset,
                analyze,
                drop=DAY1_INDEXES + extra_drops,
                title="WITHOUT the Day 1 indexes",
            )
        else:
            drop = (DAY1_INDEXES if options["without_index"] else []) + extra_drops
            self.print_plan(queryset, analyze, drop=drop, title="Plan")

    def filters_from(self, options):
        """The API-style filters to apply. With none given, pick the first movie that has shows.

        A query for one movie is what the movie page sends, and it's the query the Day 1
        (movie_id, start_time) index was made for.
        """
        filters = {
            name: options[name]
            for name in ("movie", "theatre", "city", "date")
            if options[name] is not None
        }
        if filters:
            return filters

        movie = Movie.objects.filter(showtimes__isnull=False).order_by("id").first()
        if movie is None:
            raise CommandError("There are no showtimes. Run `python manage.py seed_data` first.")
        self.stdout.write(f"No filter given: using --movie {movie.id} ({movie.title}).")
        return {"movie": movie.id}

    def print_plan(self, queryset, analyze, drop, title):
        """Print one plan, with the given indexes dropped (and restored) around it."""
        heading = f"--- {title}"
        if drop:
            heading += f" (dropped for this run only: {', '.join(drop)})"
        self.stdout.write(self.style.MIGRATE_HEADING(heading))

        try:
            with indexes_dropped(drop):
                plan = explain(queryset, analyze=analyze)
        except ValueError as error:
            raise CommandError(error) from error

        self.stdout.write(plan + "\n")
