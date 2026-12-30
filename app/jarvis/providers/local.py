"""Termine und Aufgaben in der eigenen Datenbank."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta

from ..auth import User
from ..db import Database
from .base import NotFound

STEPS = {
    "daily": lambda n: relativedelta(days=n),
    "weekly": lambda n: relativedelta(weeks=n),
    "monthly": lambda n: relativedelta(months=n),
    "yearly": lambda n: relativedelta(years=n),
}


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="minutes")


def occurrences(first: datetime, duration: timedelta, repeat: str, start: datetime, end: datetime):
    """Alle Anfangszeiten, deren Termin den Zeitraum [start, end) berührt."""
    n = 0
    while True:
        # Immer vom ersten Termin aus rechnen, damit der 31. nicht zum 28. wird.
        begin = first + STEPS[repeat](n) if n else first
        if begin >= end:
            return
        if begin + duration > start or begin >= start:
            yield begin
        if repeat == "none":
            return
        n += 1


class LocalCalendar:
    def __init__(self, db: Database, now):
        self.db, self.now = db, now

    def events(self, user: User, start: datetime, end: datetime) -> list[dict]:
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT e.*, u.name AS owner FROM events e JOIN users u ON u.id = e.owner_id "
                "WHERE (e.shared OR e.owner_id = ?) AND e.start < ? AND (e.repeat != 'none' OR e.end >= ?)",
                (user.id, _iso(end), _iso(start)),
            ).fetchall()
        result = []
        for row in rows:
            first = datetime.fromisoformat(row["start"])
            duration = datetime.fromisoformat(row["end"]) - first
            for begin in occurrences(first, duration, row["repeat"], start, end):
                result.append({
                    "id": row["id"], "title": row["title"], "start": _iso(begin),
                    "end": _iso(begin + duration), "all_day": bool(row["all_day"]),
                    "location": row["location"], "repeat": row["repeat"],
                    "shared": bool(row["shared"]), "owner": row["owner"], "remind": row["remind"],
                })
        return sorted(result, key=lambda e: (e["start"], e["title"]))

    def add(self, user: User, *, title, start, end, all_day, location, repeat, shared, remind) -> int:
        with self.db.connect() as con:
            return con.execute(
                "INSERT INTO events (title, start, end, all_day, location, repeat, shared, remind, owner_id, created) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (title, _iso(start), _iso(end), all_day, location, repeat, shared, remind, user.id,
                 self.now().isoformat()),
            ).lastrowid

    def delete(self, user: User, event_id: int) -> None:
        with self.db.connect() as con:
            cur = con.execute(
                "DELETE FROM events WHERE id = ? AND (shared OR owner_id = ?)", (event_id, user.id))
            if not cur.rowcount:
                raise NotFound

    def reminders(self, start: datetime, end: datetime) -> list[dict]:
        with self.db.connect() as con:
            rows = con.execute("SELECT * FROM events WHERE remind IS NOT NULL").fetchall()
        result = []
        for row in rows:
            lead = timedelta(minutes=row["remind"])
            first = datetime.fromisoformat(row["start"])
            created = datetime.fromisoformat(row["created"]) if row["created"] else None
            for begin in occurrences(first, timedelta(0), row["repeat"], start, end + lead):
                due = begin - lead
                # Kurzfristig eingetragen, der Zeitpunkt der Erinnerung ist schon vorbei: sofort erinnern.
                if created and due < created <= begin:
                    due = created
                if not start <= due < end:
                    continue
                when = f"{begin:%d.%m.}" + ("" if row["all_day"] else f" um {begin:%H:%M} Uhr")
                result.append({
                    "key": f"termin-{row['id']}-{_iso(begin)}", "title": row["title"],
                    "body": ", ".join(filter(None, [when, row["location"]])),
                    "owner_id": row["owner_id"], "shared": bool(row["shared"])})
        return result


class LocalTasks:
    def __init__(self, db: Database, timezone: ZoneInfo):
        self.db = db
        self.timezone = timezone

    def lists(self, user: User) -> list[dict]:
        """Listen mit offenen Aufgaben und denen, die heute erledigt wurden."""
        today = datetime.now(self.timezone).date().isoformat()
        with self.db.connect() as con:
            lists = [dict(r) for r in con.execute(
                "SELECT l.id, l.name, l.kind, l.shared, u.name AS owner FROM lists l "
                "JOIN users u ON u.id = l.owner_id WHERE l.shared OR l.owner_id = ? ORDER BY l.id",
                (user.id,))]
            for item in lists:
                item["shared"] = bool(item["shared"])
                item["tasks"] = [
                    {"id": r["id"], "title": r["title"], "due": r["due"], "done": r["done_at"] is not None}
                    for r in con.execute(
                        "SELECT * FROM tasks WHERE list_id = ? AND (done_at IS NULL OR done_at >= ?) "
                        "ORDER BY done_at IS NOT NULL, due IS NULL, due, id", (item["id"], today))]
        return lists

    def _check_list(self, con, user: User, list_id: int) -> None:
        if not con.execute("SELECT 1 FROM lists WHERE id = ? AND (shared OR owner_id = ?)",
                           (list_id, user.id)).fetchone():
            raise NotFound

    def _check_task(self, con, user: User, task_id: int) -> None:
        row = con.execute("SELECT list_id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise NotFound
        self._check_list(con, user, row["list_id"])

    def add_list(self, user: User, *, name, kind, shared) -> int:
        with self.db.connect() as con:
            return con.execute("INSERT INTO lists (name, kind, shared, owner_id) VALUES (?, ?, ?, ?)",
                               (name, kind, shared, user.id)).lastrowid

    def delete_list(self, user: User, list_id: int) -> None:
        with self.db.connect() as con:
            self._check_list(con, user, list_id)
            con.execute("DELETE FROM lists WHERE id = ?", (list_id,))

    def add_task(self, user: User, list_id: int, *, title, due) -> int:
        with self.db.connect() as con:
            self._check_list(con, user, list_id)
            return con.execute("INSERT INTO tasks (title, due, list_id) VALUES (?, ?, ?)",
                               (title, _iso(due) if due else None, list_id)).lastrowid

    def set_done(self, user: User, task_id: int, done: bool) -> None:
        now = _iso(datetime.now(self.timezone).replace(tzinfo=None))
        with self.db.connect() as con:
            self._check_task(con, user, task_id)
            con.execute("UPDATE tasks SET done_at = ? WHERE id = ?", (now if done else None, task_id))

    def delete_task(self, user: User, task_id: int) -> None:
        with self.db.connect() as con:
            self._check_task(con, user, task_id)
            con.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    def reminders(self, start: datetime, end: datetime) -> list[dict]:
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT t.id, t.title, t.due, l.name, l.owner_id, l.shared FROM tasks t "
                "JOIN lists l ON l.id = t.list_id WHERE t.done_at IS NULL AND t.due IS NOT NULL").fetchall()
        return [{"key": f"aufgabe-{r['id']}-{r['due']}", "title": r["title"], "body": r["name"],
                 "owner_id": r["owner_id"], "shared": bool(r["shared"])}
                for r in rows if start <= datetime.fromisoformat(r["due"]) < end]
