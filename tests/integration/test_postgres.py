import os

import psycopg

DATABASE_URL = os.environ["DATABASE_URL"]


def test_postgres_is_the_version_we_build_for() -> None:
    with psycopg.connect(DATABASE_URL, connect_timeout=5) as connection:
        major_version = connection.info.server_version // 10_000

    assert major_version == 18
