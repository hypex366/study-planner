"""Automated tests for the SQLite layer.

Run from this directory with: python -m unittest -v test_database
Each test uses a temporary database and leaves the project's vc_study.db alone.
"""

from pathlib import Path
import tempfile
import unittest

from database import Database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_vc_study.db"
        self.db = Database(self.db_path)

    def tearDown(self):
        self.db.close()
        self.temp_dir.cleanup()

    @staticmethod
    def task(title="Test task", **overrides):
        result = {
            "title": title,
            "subject": "Programming",
            "due_date": "2026-12-30",
            "priority": "Normal",
            "description": "Test description",
            "notes": "Test notes",
        }
        result.update(overrides)
        return result

    def test_add_and_read_task(self):
        """T1: a valid task is saved and the record count increases by one."""
        before = len(self.db.get_tasks())
        task_id = self.db.add_task(self.task())
        tasks = self.db.get_tasks()

        self.assertEqual(len(tasks), before + 1)
        saved = next(task for task in tasks if task["id"] == task_id)
        self.assertEqual(saved["title"], "Test task")
        self.assertEqual(saved["subject"], "Programming")
        self.assertEqual(saved["due_date"], "2026-12-30")

    def test_edit_preserves_id_and_other_records(self):
        """T2: editing changes only the selected row and keeps its ID."""
        first_id = self.db.add_task(self.task("First"))
        second_id = self.db.add_task(self.task("Second", subject="Math"))

        self.db.update_task(first_id, self.task("Updated", priority="High"))
        tasks = {task["id"]: task for task in self.db.get_tasks()}

        self.assertEqual(tasks[first_id]["title"], "Updated")
        self.assertEqual(tasks[first_id]["priority"], "High")
        self.assertEqual(tasks[second_id]["title"], "Second")
        self.assertEqual(tasks[second_id]["subject"], "Math")

    def test_delete_removes_only_selected_task(self):
        """T3: the database deletion operation removes only the selected row.

        The confirmation dialog is a UI behavior and must be checked manually.
        """
        first_id = self.db.add_task(self.task("Delete me"))
        second_id = self.db.add_task(self.task("Keep me"))

        self.db.delete_task(first_id)
        tasks = self.db.get_tasks()

        self.assertEqual([task["id"] for task in tasks], [second_id])

    def test_completed_timestamp_is_set_and_cleared(self):
        task_id = self.db.add_task(self.task())

        self.db.set_completed(task_id, True)
        completed = next(task for task in self.db.get_tasks() if task["id"] == task_id)
        self.assertEqual(completed["completed"], 1)
        self.assertTrue(completed["completed_at"])

        self.db.set_completed(task_id, False)
        active = next(task for task in self.db.get_tasks() if task["id"] == task_id)
        self.assertEqual(active["completed"], 0)
        self.assertEqual(active["completed_at"], "")

    def test_focus_session_is_persisted_and_linked(self):
        task_id = self.db.add_task(self.task())

        self.db.record_focus_session(task_id, 25)
        payload = self.db.export_payload()

        self.assertEqual(len(payload["focus_sessions"]), 1)
        self.assertEqual(payload["focus_sessions"][0]["task_id"], task_id)
        self.assertEqual(payload["focus_sessions"][0]["minutes"], 25)

    def test_data_survives_reopening_database(self):
        """T7: a saved row remains present after closing and reopening SQLite."""
        task_id = self.db.add_task(self.task("Persistent task"))
        self.db.close()
        self.db = Database(self.db_path)

        tasks = self.db.get_tasks()
        self.assertEqual(sum(task["title"] == "Persistent task" for task in tasks), 1)
        self.assertEqual(tasks[0]["id"], task_id)

    def test_new_empty_database_accepts_first_task(self):
        """T8: an isolated empty database starts empty and accepts a task."""
        self.assertEqual(self.db.get_tasks(), [])
        task_id = self.db.add_task(self.task("First task in empty DB"))

        tasks = self.db.get_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["id"], task_id)

    def test_invalid_restore_does_not_replace_existing_data(self):
        existing_id = self.db.add_task(self.task("Keep existing"))

        with self.assertRaises(ValueError):
            self.db.restore_payload({"tasks": [{"title": "   "}]})

        tasks = self.db.get_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["id"], existing_id)
        self.assertEqual(tasks[0]["title"], "Keep existing")


if __name__ == "__main__":
    unittest.main()
