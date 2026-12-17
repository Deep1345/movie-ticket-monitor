"""Smoke tests: prove pytest, pytest-django and PostgreSQL are wired up.

Real catalogue tests arrive on Day 1 (D01.S4).
"""

import pytest
from django.db import connection


@pytest.mark.django_db
def test_database_is_postgresql():
    assert connection.vendor == "postgresql"


def test_admin_login_page_loads(client):
    response = client.get("/admin/login/")
    assert response.status_code == 200
