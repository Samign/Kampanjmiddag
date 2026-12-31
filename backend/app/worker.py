"""The background job.   python -m app.worker         refresh every day at REFRESH_AT
                         python -m app.worker --once  refresh now and exit"""

import asyncio
import hashlib
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import settings
from .db import connect, migrate
from .nutrition.matcher import install_basics
from .pipeline import refresh
from .recipes import recalculate

log = logging.getLogger("worker")


def next_run(now: datetime, at: str) -> datetime:
    hour, minute = map(int, at.split(":"))
    run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return run if run > now else run + timedelta(days=1)


async def run_once() -> None:
    with connect(autocommit=True) as conn:
        # One refresh at a time, also when --once is started next to the scheduled worker
        if not conn.execute("SELECT pg_try_advisory_lock(hashtext('kampanjmiddag-refresh')) AS ok").fetchone()["ok"]:
            log.warning("Another refresh is running")
            return
        await refresh(conn)


def is_stale() -> bool:
    with connect() as conn:
        return conn.execute("""SELECT NOT EXISTS (SELECT 1 FROM store_runs
                               WHERE succeeded_at > now() - interval '20 hours') AS stale""").fetchone()["stale"]


def update_saved_recipes(conn) -> int:
    """After an update of the food table or the word lists: new numbers for the recipes already saved."""
    app = Path(__file__).parent
    code = [app / "vocabulary.py", app / "ingredients.py", *sorted((app / "nutrition").glob("*.*")), *sorted((app / "parsing").glob("*.py"))]
    version = hashlib.sha256(b"".join(p.read_bytes() for p in code if p.suffix in (".py", ".txt", ".json"))).hexdigest()
    if conn.execute("SELECT 1 FROM meta WHERE key = 'food_version' AND value = %s", (version,)).fetchone():
        return 0
    count = recalculate(conn)
    conn.execute("""INSERT INTO meta (key, value) VALUES ('food_version', %s)
                    ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value""", (version,))
    return count


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    with connect(autocommit=True) as conn:
        migrate(conn)
        install_basics(conn)
        if updated := update_saved_recipes(conn):
            log.info("Food tables have changed: recalculated %d recipes", updated)
    if "--once" in sys.argv:
        return await run_once()
    zone = ZoneInfo(settings().timezone)
    due = is_stale()                                   # don't wait until tomorrow on the first start
    while True:
        if due:
            try:
                await run_once()
            except Exception:
                log.exception("Refresh failed")
        run = next_run(datetime.now(zone), settings().refresh_at)
        log.info("Next refresh: %s", run)
        await asyncio.sleep((run - datetime.now(zone)).total_seconds())
        due = True


if __name__ == "__main__":
    asyncio.run(main())
