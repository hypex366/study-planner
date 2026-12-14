# VC Study — v1.1

A desktop study planner built with Python, CustomTkinter, and SQLite.

## Features
- Create, edit, delete, and complete study tasks
- Subject, deadline, priority, and notes
- Purple-accented design with Dark, Light, and System appearance modes
- Relative deadline labels and overdue highlighting
- Sort tasks by deadline
- Filters for All, Today, This week, Active, and Completed
- Dashboard with today's tasks, overdue count, completion percentage, and next deadline
- Search and automatic SQLite storage

## Run
```bash
python -m pip install -r requirements.txt
python main.py
```

Dates accept `YYYY-MM-DD` and `DD.MM.YYYY` (also `DD/MM/YYYY`). Dates are stored in ISO format in SQLite.

The local database `vc_study.db` is created automatically next to the app.
