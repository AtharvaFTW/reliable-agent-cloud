import os

import psycopg

ADMIN_DATABASE_URL = os.environ["ADMIN_DATABASE_URL"]


def test_postgres_is_the_version_we_build_for() -> None:
    with psycopg.connect(ADMIN_DATABASE_URL, connect_timeout=5) as connection:
        major_version = connection.info.server_version // 10_000

    assert major_version == 18
