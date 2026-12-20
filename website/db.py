"""Database access. Settings are read from website/.env."""
import os
from pathlib import Path

from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

# .env is in the same folder as this file, no matter where the app is started from
load_dotenv(Path(__file__).with_name(".env"))

# app.py must call pool.open() on startup and pool.close() on shutdown
pool = AsyncConnectionPool(
    open=False,
    kwargs={
        "host": os.environ["DB_HOST"],
        "port": os.environ["DB_PORT"],
        "dbname": os.environ["DB_NAME"],
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        # Rows become dicts, so you can write row["id"] instead of row[0]
        "row_factory": dict_row,
    },
)


async def fetch(query, params=()):
    """Run a query and return all rows as dicts."""
    async with pool.connection() as conn:
        cur = await conn.execute(query, params)
        return await cur.fetchall()


async def get_devices(user_id):
    """Return the user's devices, each with its newest measurement (None if it has none)."""
    # DISTINCT ON (d.id) keeps only the first row per device, and ORDER BY puts the newest first.
    # LEFT JOIN keeps devices that have no measurements yet. (user_id,) is a tuple with one item
    return await fetch(
        """
        SELECT DISTINCT ON (d.id)
               d.id, d.device_name, m.latitude, m.longitude, m.status, m.device_timestamp
        FROM devices d
        LEFT JOIN measurement m ON m.device_id = d.id
        WHERE d.user_id = %s
        ORDER BY d.id, m.device_timestamp DESC NULLS LAST
        """,
        (user_id,),
    )


async def get_positions(user_id):
    """Return every position the user's devices have been at in the last 24 hours, and if jamming was detected there."""
    # LIKE '%%JAMMING%%' = the status contains the word JAMMING. %% = a normal % sign, because psycopg uses % for parameters
    return await fetch(
        """
        SELECT m.id, m.latitude, m.longitude, m.status LIKE '%%JAMMING%%' AS jammed
        FROM measurement m
        JOIN devices d ON d.id = m.device_id
        WHERE d.user_id = %s
          AND m.device_timestamp > now() - interval '24 hours'
          AND m.latitude IS NOT NULL AND m.longitude IS NOT NULL
        """,
        (user_id,),
    )


async def get_grid(user_id, cell_size=0.01):
    """Return the last 24 hours' measurement counts per map cell and status.

    lat and lon are the cell's south-west corner; cell_size is in degrees.
    """
    # floor(x / size) * size rounds down to the nearest cell, e.g. 57.0148 -> 57.01.
    # GROUP BY 1, 2, 3 = group by the first three columns: lat, lon and status
    return await fetch(
        """
        SELECT floor(m.latitude / %(size)s::float8) * %(size)s::float8 AS lat,
               floor(m.longitude / %(size)s::float8) * %(size)s::float8 AS lon,
               m.status, count(*) AS count
        FROM measurement m
        JOIN devices d ON d.id = m.device_id
        WHERE d.user_id = %(user_id)s
          AND m.device_timestamp > now() - interval '24 hours'
        GROUP BY 1, 2, 3
        """,
        {"size": cell_size, "user_id": user_id},
    )
