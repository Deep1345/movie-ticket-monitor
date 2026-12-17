"""Smoke tests: prove pytest, pytest-django and PostgreSQL are wired up.

The real catalogue tests are in test_models.py and test_seed_data.py.
"""

import pytest
from django.db import connection


@pytest.mark.django_db
def test_database_is_postgresql():
    assert connection.vendor == "postgresql"


def test_admin_login_page_loads(client):
    response = client.get("/admin/login/")
    assert response.status_code == 200
