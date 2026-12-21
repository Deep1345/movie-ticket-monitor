"""Models for alerts: what changed (ChangeEvent) and who was told about it (Notification).

The flow (built on Day 11 in alerts/services.py):

    a showtime changes  ->  one ChangeEvent  ->  one Notification per matching watchlist

"Exactly once" is enforced by the database, not only by Python checks. Retries, duplicate tasks
and two workers racing can all try to save the same thing twice; unique constraints make the
second attempt fail (or, with bulk_create(ignore_conflicts=True), quietly do nothing):
- ChangeEvent.event_key is unique: the same change is recorded once;
- (subscription, event) is unique on Notification: a watchlist is told about an event once.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from catalog.models import City, Movie, Showtime, Theatre
from watchlists.models import EventType, Subscription


class ChangeEvent(models.Model):
    """Something users may want to hear about, e.g. "seats are available again for this show".

    Which links are filled depends on the type:
    - new_movie_in_city: city and movie (no theatre or showtime);
    - every other type: city, movie, theatre and showtime.
    """

    # The same list of types watchlists subscribe to (one source of truth: watchlists/models.py).
    type = models.CharField(max_length=30, choices=EventType.choices)

    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="change_events")
    movie = models.ForeignKey(
        Movie, on_delete=models.PROTECT, null=True, blank=True, related_name="change_events"
    )
    theatre = models.ForeignKey(
        Theatre, on_delete=models.PROTECT, null=True, blank=True, related_name="change_events"
    )
    # SET_NULL, not CASCADE or PROTECT: showtimes are replaced by seed_data --reset (and old ones
    # will be cleaned up later). Users must not lose their alerts when that happens, and the
    # reset must not be blocked. The event keeps its city, movie and theatre; only the link to
    # the exact show is cleared.
    showtime = models.ForeignKey(
        Showtime, on_delete=models.SET_NULL, null=True, blank=True, related_name="change_events"
    )

    # The showtime's status before and after, e.g. sold_out -> available. Empty when it doesn't
    # apply (a new showtime has no "before"; a new movie has no status at all).
    old_status = models.CharField(max_length=20, choices=Showtime.Status.choices, blank=True)
    new_status = models.CharField(max_length=20, choices=Showtime.Status.choices, blank=True)

    # A fingerprint of the change, e.g. a hash of (type, showtime, new_status), computed by
    # alerts/services.py on Day 11. unique=True: saving the same change twice is impossible.
    event_key = models.CharField(max_length=64, unique=True)

    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.get_type_display()}: {self.describe()}"

    def describe(self):
        """A short sentence for people, e.g. "King · PVR Sathyam, Chennai · Wed 24 Dec, 7:05 pm".

        Uses only what's linked, so it still works after the showtime was deleted.
        The caller should load city, movie, theatre and showtime with select_related.
        """
        parts = [self.movie.title if self.movie else "A movie"]
        if self.theatre:
            parts.append(f"{self.theatre.name}, {self.city.name}")
        else:
            parts.append(self.city.name)
        if self.showtime:
            start = timezone.localtime(self.showtime.start_time)  # shown in Indian time
            parts.append(
                start.strftime("%a %d %b, %-I:%M %p").replace("AM", "am").replace("PM", "pm")
            )
        return " · ".join(parts)


class Notification(models.Model):
    """One alert for one user: "this event matched your watchlist"."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    # SET_NULL: deleting a watchlist keeps the alerts it already produced (they're history).
    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    event = models.ForeignKey(ChangeEvent, on_delete=models.CASCADE, related_name="notifications")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        # Newest first. The id only ever grows, which is also what ?after_id= relies on.
        ordering = ["-id"]
        constraints = [
            # A watchlist is told about an event at most once, even if two workers try at once.
            models.UniqueConstraint(
                fields=["subscription", "event"], name="notification_once_per_subscription"
            ),
        ]
        indexes = [
            # "My notifications, newest first": WHERE user_id = X ORDER BY id DESC.
            models.Index(fields=["user", "-id"], name="notification_user_newest"),
            # "How many unread?" runs every few seconds for every logged-in user (the badge).
            # A *partial* index only contains unread rows, so it stays small however many old,
            # read notifications pile up.
            models.Index(
                fields=["user"], condition=Q(is_read=False), name="notification_user_unread"
            ),
        ]

    def __str__(self):
        state = "read" if self.is_read else "unread"
        return f"{self.user} · {self.event.get_type_display()} ({state})"
