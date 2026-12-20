"""SQLite storage for VC Study.

The schema upgrades the original v1 database in place. Existing tasks and the
user's vc_study.db file are preserved; new columns are added with safe defaults.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


class Database:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.path = Path(db_path) if db_path else Path(__file__).resolve().parent / "vc_study.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path))
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._create_or_upgrade_schema()

    def _create_or_upgrade_schema(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT '',
                due_date TEXT NOT NULL DEFAULT '',
                priority TEXT NOT NULL DEFAULT 'Normal',
                notes TEXT NOT NULL DEFAULT '',
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                description TEXT NOT NULL DEFAULT '',
                completed_at TEXT NOT NULL DEFAULT ''
            )"""
        )
        columns = {row["name"] for row in self.connection.execute("PRAGMA table_info(tasks)")}
        additions = {
            "description": "TEXT NOT NULL DEFAULT ''",
            "completed_at": "TEXT NOT NULL DEFAULT ''",
        }
        for name, definition in additions.items():
            if name not in columns:
                self.connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {definition}")
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS focus_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER,
                started_at TEXT NOT NULL,
                minutes INTEGER NOT NULL,
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL
            )"""
        )
        self.connection.execute("CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_date)")
        self.connection.execute("CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks(completed)")
        self.connection.commit()

    def get_tasks(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """SELECT * FROM tasks
               ORDER BY completed ASC,
                 CASE WHEN due_date = '' THEN 1 ELSE 0 END,
                 due_date ASC,
                 CASE priority WHEN 'High' THEN 0 WHEN 'Normal' THEN 1 ELSE 2 END,
                 id DESC"""
        ).fetchall()
        return [dict(row) for row in rows]

    def add_task(self, task: dict[str, Any]) -> int:
        cursor = self.connection.execute(
            """INSERT INTO tasks
               (title, subject, due_date, priority, notes, description)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (task["title"], task.get("subject", ""), task.get("due_date", ""),
             task.get("priority", "Normal"), task.get("notes", ""),
             task.get("description", "")),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def update_task(self, task_id: int, task: dict[str, Any]) -> None:
        self.connection.execute(
            """UPDATE tasks SET title=?, subject=?, due_date=?, priority=?,
               notes=?, description=? WHERE id=?""",
            (task["title"], task.get("subject", ""), task.get("due_date", ""),
             task.get("priority", "Normal"), task.get("notes", ""),
             task.get("description", ""), task_id),
        )
        self.connection.commit()

    def set_completed(self, task_id: int, completed: bool) -> None:
        stamp = datetime.now().isoformat(timespec="seconds") if completed else ""
        self.connection.execute(
            "UPDATE tasks SET completed=?, completed_at=? WHERE id=?",
            (int(completed), stamp, task_id),
        )
        self.connection.commit()

    def delete_task(self, task_id: int) -> None:
        self.connection.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        self.connection.commit()

    def record_focus_session(self, task_id: int | None, minutes: int) -> None:
        self.connection.execute(
            "INSERT INTO focus_sessions(task_id, started_at, minutes) VALUES (?, ?, ?)",
            (task_id, datetime.now().isoformat(timespec="seconds"), minutes),
        )
        self.connection.commit()

    def get_focus_minutes_since(self, iso_date: str) -> int:
        row = self.connection.execute(
            "SELECT COALESCE(SUM(minutes), 0) AS total FROM focus_sessions WHERE started_at >= ?",
            (iso_date,),
        ).fetchone()
        return int(row["total"])

    def export_payload(self) -> dict[str, Any]:
        sessions = [dict(row) for row in self.connection.execute(
            "SELECT id, task_id, started_at, minutes FROM focus_sessions ORDER BY id"
        ).fetchall()]
        return {
            "format": "vc-study-backup",
            "version": 2,
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "tasks": self.get_tasks(),
            "focus_sessions": sessions,
        }

    def restore_payload(self, payload: dict[str, Any]) -> int:
        tasks = payload.get("tasks") if isinstance(payload, dict) else None
        if not isinstance(tasks, list):
            raise ValueError("Backup must contain a 'tasks' list.")
        sessions = payload.get("focus_sessions", [])
        if not isinstance(sessions, list):
            raise ValueError("Backup focus_sessions must be a list.")
        normalized: list[dict[str, Any]] = []
        for item in tasks:
            if not isinstance(item, dict) or not str(item.get("title", "")).strip():
                raise ValueError("Every task in the backup must have a title.")
            normalized.append(item)
        restored_ids: set[int] = set()
        with self.connection:
            self.connection.execute("DELETE FROM focus_sessions")
            self.connection.execute("DELETE FROM tasks")
            for item in normalized:
                values = (str(item["title"]).strip(), str(item.get("subject", "")),
                          str(item.get("due_date", "")), str(item.get("priority", "Normal")),
                          str(item.get("notes", "")), str(item.get("description", "")),
                          int(bool(item.get("completed", 0))),
                          str(item.get("created_at", datetime.now().isoformat(timespec="seconds"))),
                          str(item.get("completed_at", "")))
                item_id = item.get("id")
                if isinstance(item_id, int) and item_id > 0 and item_id not in restored_ids:
                    self.connection.execute(
                        """INSERT INTO tasks
                           (id, title, subject, due_date, priority, notes, description,
                            completed, created_at, completed_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (item_id, *values),
                    )
                    restored_ids.add(item_id)
                else:
                    cursor = self.connection.execute(
                        """INSERT INTO tasks
                           (title, subject, due_date, priority, notes, description,
                            completed, created_at, completed_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", values,
                    )
                    restored_ids.add(int(cursor.lastrowid))
            for session in sessions:
                if not isinstance(session, dict):
                    continue
                try:
                    minutes = int(session.get("minutes", 0))
                except (TypeError, ValueError):
                    continue
                if minutes <= 0 or not session.get("started_at"):
                    continue
                old_task_id = session.get("task_id")
                task_id = old_task_id if isinstance(old_task_id, int) and old_task_id in restored_ids else None
                self.connection.execute(
                    "INSERT INTO focus_sessions(task_id, started_at, minutes) VALUES (?, ?, ?)",
                    (task_id, str(session["started_at"]), minutes),
                )
        return len(normalized)

    def close(self) -> None:
        self.connection.close()

