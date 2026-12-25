"""M2 slice 3 part C: measurements of GET /work-items with 500 items (K17).

Run with output shown, to read the numbers:
    sh ../test-isolated.sh m2s3a tests/integration/test_m2_work_item_perf.py -s

The test asserts only that the statement count of a page does not depend on
the page size or on the caller's scope. Times and plans are printed, not
asserted, because they depend on the machine.
"""

import statistics
import time

import pytest
from sqlalchemy import event

from src.core.db import engine
from tests.integration import test_m2_work_item_reads as reads
from tests.integration.test_m2_work_item_reads import _as, _base, _bulk

REPEATS = 5

world = reads.world  # pytest fixture from the reads module


@pytest.fixture()
def big_project(db_session, world):
    """500 live items: 250 created by `own` (its own scope), 245 created by the
    owner and assigned to `assigned`, plus the five fixture items."""
    _bulk(db_session, world, 250, start=1000, creator="own")
    _bulk(db_session, world, 245, start=1250, creator="owner", assignee="assigned")
    return world


def _statements(call):
    seen = []

    def listener(_connection, _cursor, statement, parameters, _context, _many):
        seen.append((statement, parameters))

    event.listen(engine, "before_cursor_execute", listener)
    try:
        response = call()
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    return response, seen


@pytest.mark.parametrize("who", ["all", "own", "assigned"])
def test_list_page_of_200_has_a_fixed_statement_count(
    client, big_project, db_session, who
):
    _as(client, big_project, who)
    url = _base(big_project)
    response, statements = _statements(lambda: client.get(url, params={"limit": 200}))
    assert response.status_code == 200
    assert len(response.json()["items"]) == 200
    small, small_statements = _statements(lambda: client.get(url, params={"limit": 5}))
    assert len(small.json()["items"]) == 5
    assert len(statements) == len(small_statements), (who, len(statements))

    durations = []
    for _ in range(REPEATS):
        started = time.perf_counter()
        client.get(url, params={"limit": 200})
        durations.append((time.perf_counter() - started) * 1000)
    print(
        f"\n[perf] scope={who} page=200 statements={len(statements)} "
        f"median_ms={statistics.median(durations):.1f} "
        f"min_ms={min(durations):.1f} max_ms={max(durations):.1f}"
    )

    # EXPLAIN of the item query itself: the statement that reads work_item rows
    # with the page limit. Printed for the record; no index is added here.
    list_sql = [
        (sql, params)
        for sql, params in statements
        if "FROM work_item" in sql and "LIMIT" in sql
    ]
    assert list_sql, "list query not found"
    sql, params = list_sql[0]
    plan = db_session.connection().exec_driver_sql(
        "EXPLAIN (ANALYZE, BUFFERS) " + sql, params
    )
    print(f"[plan] scope={who}")
    for (line,) in plan:
        print("   " + line)
    db_session.rollback()
