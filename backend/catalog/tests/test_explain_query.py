"""Tests for the explain_query command and its helpers (catalog/query_plans.py).

The exact plan PostgreSQL picks depends on table sizes and statistics, so these tests don't
assert a particular plan shape. They check the command runs the right query, prints a real
plan, and, most importantly, that dropped indexes always come back.
"""

from datetime import datetime, time, timedelta
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from catalog.models import Showtime
from catalog.query_plans import (
    DAY1_INDEXES,
    explain,
    indexes_dropped,
    showtime_index_names,
    showtime_list_queryset,
    sold_out_per_theatre_queryset,
)
from catalog.tests.factories import ShowtimeFactory, TheatreFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def upcoming_show(movie, theatre):
    """One showtime tomorrow (the factory's default, so it's always 'upcoming')."""
    return ShowtimeFactory(movie=movie, theatre=theatre)


def run(*args):
    """Run `manage.py explain_query <args>` and return what it printed."""
    out = StringIO()
    call_command("explain_query", *args, stdout=out)
    return out.getvalue()


def test_day1_indexes_come_from_the_model():
    assert DAY1_INDEXES == ["showtime_theatre_start_idx", "showtime_movie_start_idx"]


def test_prints_the_analyzed_plan_for_a_movie(upcoming_show):
    output = run("--movie", str(upcoming_show.movie_id))

    assert f'"catalog_showtime"."movie_id" = {upcoming_show.movie_id}' in output  # the SQL
    assert "Execution Time" in output  # ANALYZE ran the query
    assert "Buffers" in output  # BUFFERS: pages touched
    assert "LIMIT 20" in output  # first page, like the API


def test_defaults_to_the_first_movie_with_shows(upcoming_show):
    output = run()

    assert f"using --movie {upcoming_show.movie_id}" in output


def test_no_analyze_shows_estimates_only(upcoming_show):
    output = run("--no-analyze")

    assert "cost=" in output
    assert "Execution Time" not in output  # the query was not executed


def test_without_index_drops_them_only_for_the_run(upcoming_show):
    output = run("--without-index")

    assert "dropped for this run only: showtime_theatre_start_idx" in output
    # Both indexes are still there afterwards: the drop was rolled back.
    assert set(DAY1_INDEXES) <= set(showtime_index_names())


def test_compare_prints_both_plans(upcoming_show):
    output = run("--compare")

    assert "WITH the Day 1 indexes" in output
    assert "WITHOUT the Day 1 indexes" in output
    assert output.count("Execution Time") == 2


def test_api_style_filters_are_applied(upcoming_show, city):
    output = run("--city", city.slug, "--date", timezone.localdate().isoformat())

    assert f'"catalog_city"."slug" = {city.slug}' in output


def test_unknown_index_is_an_error(upcoming_show):
    with pytest.raises(CommandError, match="No such index"):
        run("--drop-index", "no_such_index")


def test_invalid_filter_is_an_error(upcoming_show):
    with pytest.raises(CommandError, match="Invalid filters"):
        run("--date", "not-a-date")


def test_empty_database_explains_what_to_do():
    with pytest.raises(CommandError, match="seed_data"):
        run()


def test_indexes_come_back_even_after_an_error(upcoming_show):
    with pytest.raises(RuntimeError), indexes_dropped(DAY1_INDEXES):
        assert not set(DAY1_INDEXES) & set(showtime_index_names())  # gone inside the block
        raise RuntimeError("something failed mid-experiment")

    assert set(DAY1_INDEXES) <= set(showtime_index_names())


def test_helpers_work_from_the_shell(upcoming_show):
    """The Own-it task uses these directly in `manage.py shell`."""
    queryset = showtime_list_queryset(movie=upcoming_show.movie_id)

    assert list(queryset) == [upcoming_show]
    assert "Execution Time" in explain(queryset)


# --- Sold-out shows per theatre (Day 5 Own-it) ---------------------------------------------------

SOLD_OUT = Showtime.Status.SOLD_OUT


def at(days_from_today, clock):
    """An aware datetime `days_from_today` days ahead at `clock` (a time), in Indian time."""
    day = timezone.localdate() + timedelta(days=days_from_today)
    return datetime.combine(day, clock, tzinfo=timezone.get_current_timezone())


def test_sold_out_per_theatre_counts_only_tomorrows_sold_out_shows(movie, city):
    busy = TheatreFactory(city=city, name="Busy")
    quiet = TheatreFactory(city=city, name="Quiet")
    for clock in (time(0, 30), time(19, 45)):  # 00:30 tomorrow is still tomorrow
        ShowtimeFactory(movie=movie, theatre=busy, status=SOLD_OUT, start_time=at(1, clock))
    ShowtimeFactory(movie=movie, theatre=quiet, status=SOLD_OUT, start_time=at(1, time(21, 0)))
    # None of these count:
    ShowtimeFactory(movie=movie, theatre=quiet, start_time=at(1, time(10, 0)))  # available
    ShowtimeFactory(movie=movie, theatre=quiet, status=SOLD_OUT, start_time=at(0, time(23, 59)))
    ShowtimeFactory(movie=movie, theatre=quiet, status=SOLD_OUT, start_time=at(2, time(0, 0)))

    rows = list(sold_out_per_theatre_queryset())

    assert [(r["theatre__name"], r["sold_out"]) for r in rows] == [("Busy", 2), ("Quiet", 1)]
    assert rows[0]["theatre__city__name"] == city.name


def test_sold_out_per_theatre_for_a_chosen_day(movie, theatre):
    ShowtimeFactory(movie=movie, theatre=theatre, status=SOLD_OUT, start_time=at(3, time(18, 0)))

    day = timezone.localdate() + timedelta(days=3)

    assert [r["sold_out"] for r in sold_out_per_theatre_queryset(day)] == [1]
    assert list(sold_out_per_theatre_queryset()) == []  # nothing tomorrow


def test_command_explains_the_sold_out_query(upcoming_show):
    output = run("--sold-out")

    assert "sold-out shows per theatre (tomorrow)" in output
    assert "GROUP BY" in output  # the SQL is printed
    assert "actual time=" in output  # and a real EXPLAIN ANALYZE plan


def test_command_sold_out_with_a_bad_date_is_an_error():
    with pytest.raises(CommandError, match="YYYY-MM-DD"):
        run("--sold-out", "--date", "tomorrow")
