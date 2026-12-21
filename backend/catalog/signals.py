"""Signal handlers: invalidate the cached catalogue pages whenever catalogue data changes.

A *signal* is Django calling our function when something happens, here after a model's save() or
delete(). The connections are made in CatalogConfig.ready() (catalog/apps.py).

Note: bulk operations (bulk_create, queryset.update) do NOT send these signals. Code that changes
the catalogue in bulk must call bump_catalog_version() itself (see catalog/cache.py).
"""

from django.db import transaction

from .cache import bump_catalog_version


def catalogue_changed(sender, **kwargs):
    """A City, Movie, Theatre or Showtime was saved or deleted: cached pages are now stale.

    The version is bumped twice on purpose:
    1. Now, so that this process sees the change on its very next request.
    2. After the transaction commits (on_commit). Until the commit, other requests still read
       the OLD rows from the database, and one of them could cache that old data under the
       version from step 1. The second bump makes those entries unreachable as well.
       If the transaction is rolled back, the second bump never runs (and isn't needed).
    """
    if kwargs.get("raw"):
        return  # loading fixtures (loaddata): nothing is cached from them yet
    bump_catalog_version()
    transaction.on_commit(bump_catalog_version)
