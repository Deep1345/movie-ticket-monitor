"""Admin pages for alerts: change events, the notifications they produced, and Telegram."""

from django.contrib import admin

from .models import ChangeEvent, Delivery, Notification, TelegramLink


@admin.register(ChangeEvent)
class ChangeEventAdmin(admin.ModelAdmin):
    """Change events. Created by the alert logic (Day 11); the admin is mainly for looking."""

    list_display = ["type", "city", "movie", "theatre", "old_status", "new_status", "created_at"]
    list_filter = ["type", "city"]
    search_fields = ["movie__title", "theatre__name", "event_key"]
    list_select_related = ["city", "movie", "theatre"]
    # Thousands of showtimes: a plain id box instead of a dropdown listing them all.
    raw_id_fields = ["showtime"]
    autocomplete_fields = ["movie", "theatre"]
    date_hierarchy = "created_at"


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Notifications: which user was told about which event, and whether they've read it."""

    list_display = ["user", "event", "is_read", "created_at"]
    list_filter = ["is_read", "event__type"]
    search_fields = ["user__username"]
    list_select_related = ["user", "event", "event__city", "event__movie", "event__theatre"]
    raw_id_fields = ["user", "subscription", "event"]


@admin.register(TelegramLink)
class TelegramLinkAdmin(admin.ModelAdmin):
    """Who has linked Telegram. The connect code is a one-time secret, so it isn't shown."""

    list_display = ["user", "is_active", "linked_at"]
    list_filter = ["is_active"]
    search_fields = ["user__username"]
    raw_id_fields = ["user"]
    exclude = ["connect_code"]
    readonly_fields = ["chat_id", "code_expires_at", "linked_at"]


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    """Telegram messages: what was sent, what is waiting, and what failed (with the error)."""

    list_display = ["notification", "channel", "status", "attempts", "sent_at", "last_error"]
    list_filter = ["channel", "status"]
    search_fields = ["notification__user__username"]
    list_select_related = ["notification__user", "notification__event"]
    raw_id_fields = ["notification"]
