# VC Study

VC Study (Velocity Comfort Study) is a simple desktop study planner built with Python, CustomTkinter, and SQLite.

## Features

- Add, edit, and delete study tasks
- Mark tasks as completed
- Filter tasks by all, active, or completed
- Search by title, subject, notes, or due date
- Store a subject, due date, priority, and notes for each task
- Light, dark, and system appearance modes
- Local SQLite database created automatically

## Requirements

- Python 3.10 or newer
- pip

## Setup

1. Download and extract the project archive.
2. Open a terminal in the extracted `VC_Study` folder.
3. Install the dependency:

   ```bash
   python -m pip install -r requirements.txt
   ```

4. Start the app:

   ```bash
   python main.py
   ```

The app creates `vc_study.db` automatically in the project folder the first time it runs. The database is local and should not be committed to GitHub.

## Notes

This is a recreated starter version of VC Study packaged for local use. It is not a copy of the old repository contents.
