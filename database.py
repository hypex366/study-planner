import sqlite3
from pathlib import Path


class Database:
    def __init__(self, db_path=None):
        if db_path is None:
            db_path = Path(__file__).resolve().parent / "vc_study.db"
        self.connection = sqlite3.connect(str(db_path))
        self.connection.row_factory = sqlite3.Row
        self._create_table()

    def _create_table(self):
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT '',
                due_date TEXT NOT NULL DEFAULT '',
                priority TEXT NOT NULL DEFAULT 'Normal',
                notes TEXT NOT NULL DEFAULT '',
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.connection.commit()

    def get_tasks(self):
        rows = self.connection.execute(
            "SELECT * FROM tasks ORDER BY completed ASC, "
            "CASE priority WHEN 'High' THEN 0 WHEN 'Normal' THEN 1 ELSE 2 END, "
            "CASE WHEN due_date = '' THEN 1 ELSE 0 END, due_date ASC, id DESC"
        ).fetchall()
        return [dict(row) for row in rows]

    def add_task(self, task):
        self.connection.execute(
            "INSERT INTO tasks (title, subject, due_date, priority, notes) VALUES (?, ?, ?, ?, ?)",
            (task["title"], task.get("subject", ""), task.get("due_date", ""),
             task.get("priority", "Normal"), task.get("notes", ""))
        )
        self.connection.commit()

    def update_task(self, task_id, task):
        self.connection.execute(
            "UPDATE tasks SET title=?, subject=?, due_date=?, priority=?, notes=? WHERE id=?",
            (task["title"], task.get("subject", ""), task.get("due_date", ""),
             task.get("priority", "Normal"), task.get("notes", ""), task_id)
        )
        self.connection.commit()

    def set_completed(self, task_id, completed):
        self.connection.execute(
            "UPDATE tasks SET completed=? WHERE id=?", (int(bool(completed)), task_id)
        )
        self.connection.commit()

    def delete_task(self, task_id):
        self.connection.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        self.connection.commit()

    def close(self):
        self.connection.close()
