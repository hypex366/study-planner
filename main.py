"""VC Study desktop planner."""

from __future__ import annotations

import csv
import json
import sys
import time
import tkinter as tk
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from calendar_picker import DatePicker
from database import Database
from i18n import MONTHS, WEEKDAYS, translate
from motion import Motion
from themes import THEMES

APP_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
PURPLE = "#8656DF"
HOVER = "#7042C1"
ACCENT = "#AC8AF8"
RED = "#D65060"
GREEN = "#229578"
GOLD = "#CB8A32"
MUTED = ("#64748B", "#A8A3B7")
SURFACE = ("#FFFFFF", "#24212E")
ALT = ("#F2EFF9", "#302B3C")
BACKGROUND = ("#F7F5FC", "#191722")
LINE = ("#E2DDED", "#40394F")
VIEWS = ("Dashboard", "Tasks", "Calendar", "Statistics", "Focus", "Settings")
DEFAULTS = {"appearance": "Dark", "first_day": "Monday", "language": "ru",
            "work_minutes": 25, "break_minutes": 5, "animations": True,
            "reminders": True, "reminder_days": 1, "theme": "Violet"}


def apply_palette(name):
    palette = THEMES[name]
    globals().update(PURPLE=palette["primary"], HOVER=palette["hover"], ACCENT=palette["accent"],
                     SURFACE=palette["surface"], ALT=palette["alt"], BACKGROUND=palette["background"],
                     LINE=palette["line"], MUTED=palette["muted"])
    return palette


def reminder_candidates(tasks, today, days):
    """Return unfinished tasks due within the window, including overdue tasks."""
    result = []
    for task in tasks:
        if task["completed"]:
            continue
        try:
            due = parse_due_date(task.get("due_date", ""))
        except ValueError:
            continue
        if due and (due - today).days <= days:
            result.append(task)
    return sorted(result, key=lambda task: (task["due_date"], task["id"]))


def parse_due_date(value: str) -> date | None:
    value = (value or "").strip()
    if not value:
        return None
    for pattern in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            pass
    raise ValueError("Invalid date")


def week_start(day: date, first_day: str) -> date:
    return day - timedelta(days=(day.weekday() + (1 if first_day == "Sunday" else 0)) % 7)


class VCStudyApp(ctk.CTk):
    def __init__(self, db_path=None, settings_path=None, animate=True, notify=True):
        self.settings_path = Path(settings_path) if settings_path else APP_DIR / "settings.json"
        self.settings = dict(DEFAULTS)
        try:
            stored = json.loads(self.settings_path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                self.settings.update(stored)
        except (OSError, ValueError):
            pass
        if self.settings["language"] not in ("ru", "en"):
            self.settings["language"] = "ru"
        if self.settings["theme"] not in THEMES:
            self.settings["theme"] = "Violet"
        if self.settings["appearance"] not in ("Dark", "Light", "System"):
            self.settings["appearance"] = "Dark"
        self.palette = apply_palette(self.settings["theme"])
        for key in ("work_minutes", "break_minutes"):
            try:
                self.settings[key] = max(1, min(180, int(self.settings[key])))
            except (ValueError, TypeError):
                self.settings[key] = DEFAULTS[key]
        if self.settings["reminder_days"] not in (0, 1, 3):
            self.settings["reminder_days"] = 1
        ctk.set_appearance_mode(self.settings["appearance"])
        super().__init__()
        self.configure(fg_color=BACKGROUND)
        self.title("VC Study")
        self.after(300, self.set_window_icon)
        self.geometry("1180x780")
        self.minsize(860, 620)
        self.db = Database(db_path if db_path is not None else APP_DIR / "vc_study.db")
        self.animate = animate
        self.motion = Motion(self, animate and self.settings["animations"])
        self.nav_position = None
        self.view = "Dashboard"
        self.filters = {"status": "All", "subject": "", "priority": "Any priority",
                        "sort": "Deadline", "hide": False, "query": ""}
        self.calendar_offset = 0
        self.phase = "Work"
        self.remaining = self.settings["work_minutes"] * 60
        self.total_seconds = self.remaining
        self.running = False
        self.deadline = None
        self.timer_job = None
        self.search_job = None
        self.reminder_job = None
        self.reminder_popup = None
        self.popup_job = None
        self.notify = notify
        self.focus_task_id = None
        self.task_modal = None
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._shell()
        self.show_view("Dashboard")
        if self.notify and self.settings["reminders"]:
            self.reminder_job = self.after(1200, self.check_reminders)

    def set_window_icon(self):
        resource_dir = Path(getattr(sys, "_MEIPASS", APP_DIR))
        try:
            self.iconbitmap(str(resource_dir / "vc_study.ico"))
        except tk.TclError:
            pass

    def t(self, key, **values):
        return translate(self.settings["language"], key, **values)

    def save_settings(self):
        try:
            self.settings_path.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror(self.t("Error"), str(exc), parent=self)

    def _shell(self):
        self._rendered_view = None
        for child in self.winfo_children():
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        side = ctk.CTkFrame(self, width=218, corner_radius=0, fg_color=self.palette["side"])
        self.side = side
        side.grid(row=0, column=0, sticky="nsew")
        side.grid_propagate(False)
        brand_mark = {"stars": "✦", "waves": "≈", "leaves": "❧", "sun": "☼"}[self.palette["motif"]]
        ctk.CTkLabel(side, text=f"{brand_mark}  VC STUDY", text_color=PURPLE,
                     font=ctk.CTkFont(size=26, weight="bold")).pack(anchor="w", padx=22, pady=(28, 0))
        ctk.CTkLabel(side, text=self.t("Study planner"), text_color=MUTED).pack(anchor="w", padx=23, pady=(0, 24))
        self.nav = {}
        for name, icon in zip(VIEWS, ("⌂", "✓", "▦", "↗", "◷", "⚙")):
            button = ctk.CTkButton(side, text=f"{icon}   {self.t(name)}", anchor="w", height=42,
                                   corner_radius=12, fg_color="transparent", hover_color=ALT,
                                   text_color=("gray20", "gray90"), command=lambda n=name: self.show_view(n))
            button.pack(fill="x", padx=12, pady=4)
            self.nav[name] = (button, icon)
        self.nav_indicator = ctk.CTkFrame(side, width=4, height=22, corner_radius=3,
                                          fg_color=ACCENT)
        self.nav_position = None
        self.body = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.body.grid(row=0, column=1, sticky="nsew", padx=26, pady=22)
        self.body.grid_columnconfigure(0, weight=1)

    def move_nav_indicator(self, view):
        if self.view != view or not self.nav_indicator.winfo_exists():
            return
        target = self.nav[view][0].winfo_y() + 10
        start = self.nav_position if self.nav_position is not None else target

        def draw(position):
            self.nav_position = position
            self.nav_indicator.place(x=5, y=round(position))

        self.motion.tween("navigation", start, target, draw)

    def animate_bar(self, bar, target):
        self.motion.tween(("bar", str(bar)), 0, target, bar.set, duration=300)

    def show_view(self, view, force=False):
        # Repeated clicks on the active navigation item do not need a full
        # destroy-and-rebuild cycle. Data-changing callers use force=True.
        if not force and getattr(self, "_rendered_view", None) == view:
            return
        if self.search_job:
            self.after_cancel(self.search_job)
            self.search_job = None
        self.motion.cancel_all()
        self.view = view
        for name, (button, icon) in self.nav.items():
            button.configure(text=f"{icon}   {self.t(name)}",
                             fg_color=PURPLE if name == view else "transparent",
                             text_color="white" if name == view else ("gray20", "gray90"))
        for child in self.body.winfo_children():
            child.destroy()
        for row in range(5):
            self.body.grid_rowconfigure(row, weight=0)
        {"Dashboard": self.dashboard, "Tasks": self.tasks_page, "Calendar": self.calendar_page,
         "Statistics": self.statistics_page, "Focus": self.focus_page,
         "Settings": self.settings_page}[view]()
        self._rendered_view = view
        self.after_idle(lambda: self.move_nav_indicator(view))

    def header(self, title, subtitle=None, action=False):
        frame = ctk.CTkFrame(self.body, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(frame, text=self.t(title), font=ctk.CTkFont(size=29, weight="bold")).grid(row=0, column=0, sticky="w")
        if subtitle:
            ctk.CTkLabel(frame, text=self.t(subtitle), text_color=MUTED).grid(row=1, column=0, sticky="w", pady=(3, 0))
        if action:
            self.button(frame, "New task", self.task_dialog).grid(row=0, column=1, rowspan=2, sticky="e")
        track = ctk.CTkFrame(frame, width=100, height=4, corner_radius=2, fg_color=LINE)
        track.grid(row=2, column=0, sticky="w", pady=(9, 0))
        track.grid_propagate(False)
        accent = ctk.CTkFrame(track, width=1, height=4, corner_radius=2, fg_color=ACCENT)
        accent.place(x=0, y=0)

        def draw(width):
            accent.configure(width=max(1, round(width)))

        self.motion.tween("heading", 0, 100, draw, duration=200)

    def button(self, parent, label, command, **kwargs):
        return ctk.CTkButton(parent, text=self.t(label), command=command, fg_color=PURPLE,
                             hover_color=HOVER, corner_radius=12, **kwargs)

    def panel(self, parent):
        return ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=self.palette["radius"], border_width=1, border_color=LINE)

    def menu(self, parent, choices, selected, command, display=None, **kwargs):
        """Keep stored values independent of the language shown in the menu."""
        labels = [display(c) if display else self.t(c) for c in choices]
        lookup = dict(zip(labels, choices))
        initial = labels[choices.index(selected)] if selected in choices else labels[0]
        var = tk.StringVar(master=self, value=initial)
        return ctk.CTkOptionMenu(parent, variable=var, values=labels, fg_color=PURPLE,
                                 button_color=HOVER, button_hover_color=PURPLE,
                                 dropdown_fg_color=SURFACE, dropdown_hover_color=HOVER,
                                 command=lambda label: command(lookup[label]), **kwargs)

    def format_day(self, day):
        lang = self.settings["language"]
        return f"{WEEKDAYS[lang][day.weekday()]}, {day.day} {MONTHS[lang][day.month - 1]} {day.year}"

    def due_label(self, value):
        try:
            due = parse_due_date(value)
        except ValueError:
            return value, False
        if due is None:
            return self.t("No deadline"), False
        delta = (due - date.today()).days
        if delta < 0:
            return self.t("{days} days overdue", days=-delta), True
        if delta == 0:
            return self.t("Today"), False
        if delta == 1:
            return self.t("Tomorrow"), False
        if delta <= 3:
            return self.t("In {days} days", days=delta), False
        return due.strftime("%d.%m.%Y") if self.settings["language"] == "ru" else due.isoformat(), False

    def stat_card(self, parent, title, value, hint, color):
        card = self.panel(parent)
        motif = self.palette["motif"]
        stripe = ctk.CTkFrame(card, fg_color=color, height=3 if motif != "leaves" else 5, corner_radius=2)
        stripe.pack(fill="x" if motif in ("stars", "sun") else "none", anchor="w", padx=15, pady=(12, 0))
        if motif in ("waves", "leaves"):
            stripe.configure(width=42 if motif == "waves" else 28)
        ctk.CTkLabel(card, text=self.t(title), text_color=MUTED).pack(anchor="w", padx=15, pady=(8, 2))
        ctk.CTkLabel(card, text=value, text_color=color, font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w", padx=15)
        ctk.CTkLabel(card, text=hint, text_color=MUTED).pack(anchor="w", padx=15, pady=(1, 14))
        return card

    def dashboard(self):
        today = date.today()
        tasks = self.db.get_tasks()
        active = [t for t in tasks if not t["completed"]]
        due_today = sum(t.get("due_date") == today.isoformat() for t in active)
        overdue = sum(self.due_label(t.get("due_date", ""))[1] for t in active)
        done = sum(bool(t["completed"]) for t in tasks)
        self.header("Study dashboard", action=True)
        daily = [task for task in tasks if task.get("due_date") == today.isoformat()]
        daily_done = sum(bool(task["completed"]) for task in daily)
        hero = ctk.CTkFrame(self.body, fg_color=self.palette["hero"], corner_radius=self.palette["radius"] + 2)
        hero.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        hero.grid_columnconfigure(0, weight=1)
        hour = datetime.now().hour
        greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        ctk.CTkLabel(hero, text=self.t(greeting), text_color="#FFFFFF",
                     font=ctk.CTkFont(size=25, weight="bold")).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 0))
        ctk.CTkLabel(hero, text=self.format_day(today), text_color=self.palette["hero_muted"]).grid(
            row=1, column=0, sticky="w", padx=20, pady=(0, 16))
        art = tk.Canvas(hero, width=90, height=62, bg=self.palette["hero"], highlightthickness=0, bd=0)
        art.grid(row=0, column=1, rowspan=2, padx=4)
        self.draw_theme_art(art)
        progress = ctk.CTkFrame(hero, fg_color="transparent")
        progress.grid(row=0, column=2, rowspan=2, sticky="e", padx=20, pady=12)
        ctk.CTkLabel(progress, text=self.t("Today's progress"), text_color=self.palette["hero_muted"]).pack(anchor="w")
        ctk.CTkLabel(progress, text=self.t("{done} of {total}", done=daily_done, total=len(daily)),
                     text_color="#FFFFFF", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w")
        bar = ctk.CTkProgressBar(progress, width=150, height=6, fg_color=self.palette["hero_track"],
                                 progress_color=self.palette["accent"])
        bar.pack(anchor="w", pady=(4, 0))
        self.animate_bar(bar, daily_done / len(daily) if daily else 0)
        cards = ctk.CTkFrame(self.body, fg_color="transparent")
        cards.grid(row=2, column=0, sticky="ew", pady=(0, 16))
        values = [("Due today", str(due_today), self.format_day(today), PURPLE),
                  ("Overdue tasks", str(overdue), "", RED if overdue else PURPLE),
                  ("Progress", f"{round(done / len(tasks) * 100) if tasks else 0}%",
                   self.t("{done} of {total}", done=done, total=len(tasks)), GREEN),
                  ("Focus today", self.t("{minutes} min", minutes=self.db.get_focus_minutes_since(today.isoformat())), "", GOLD)]
        for i, (title, value, hint, color) in enumerate(values):
            cards.grid_columnconfigure(i, weight=1, uniform="cards")
            card = self.stat_card(cards, title, value, hint, color)
            card.grid(row=0, column=i, sticky="ew", padx=4)
            if title == "Progress":
                bar = ctk.CTkProgressBar(card, height=5, progress_color=GREEN)
                bar.pack(fill="x", padx=15, pady=(0, 12))
                self.animate_bar(bar, done / len(tasks) if tasks else 0)
        lower = ctk.CTkFrame(self.body, fg_color="transparent")
        lower.grid(row=3, column=0, sticky="nsew")
        self.body.grid_rowconfigure(3, weight=1)
        lower.grid_columnconfigure(0, weight=3)
        lower.grid_columnconfigure(1, weight=2)
        lower.grid_rowconfigure(0, weight=1)
        deadlines = self.panel(lower)
        deadlines.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ctk.CTkLabel(deadlines, text=self.t("Upcoming deadlines"), font=ctk.CTkFont(size=19, weight="bold")).pack(anchor="w", padx=16, pady=14)
        upcoming = sorted((t for t in active if t.get("due_date")), key=lambda t: t["due_date"])
        if not upcoming:
            ctk.CTkLabel(deadlines, text=self.t("No deadlines yet"), text_color=MUTED).pack(padx=16, pady=20)
        for task in upcoming[:6]:
            self.task_row(deadlines, task, compact=True)
        focus = self.panel(lower)
        focus.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        ctk.CTkLabel(focus, text=self.t("Focus session"), font=ctk.CTkFont(size=19, weight="bold")).pack(anchor="w", padx=16, pady=(16, 4))
        ctk.CTkLabel(focus, text=f"{self.t('Work')} {self.settings['work_minutes']} / {self.t('Break')} {self.settings['break_minutes']}",
                     text_color=MUTED).pack(anchor="w", padx=16)
        self.button(focus, "Open timer", lambda: self.show_view("Focus")).pack(anchor="w", padx=16, pady=16)
        self.button(focus, "View tasks", lambda: self.show_view("Tasks")).pack(anchor="w", padx=16)

    def draw_theme_art(self, canvas):
        """Draw a small static illustration once, without animation callbacks."""
        color = self.palette["hero_track"]
        accent = self.palette["accent"]
        motif = self.palette["motif"]
        if motif == "waves":
            for y in (16, 28, 40):
                canvas.create_line(2, y, 22, y-6, 45, y+3, 68, y-5, 88, y,
                                   smooth=True, fill=accent if y == 28 else color, width=2)
        elif motif == "leaves":
            canvas.create_line(22, 54, 67, 8, fill=accent, width=2)
            for x, y in ((30, 43), (43, 31), (56, 19)):
                canvas.create_oval(x-12, y-10, x+2, y+1, fill=color, outline=accent)
                canvas.create_oval(x, y-1, x+14, y+9, fill=color, outline=accent)
        elif motif == "sun":
            canvas.create_oval(25, 14, 65, 54, fill=color, outline=accent, width=2)
            for x1, y1, x2, y2 in ((45, 3, 45, 10), (45, 58, 45, 61), (13, 34, 21, 34),
                                   (69, 34, 78, 34), (20, 9, 26, 15), (65, 15, 72, 8)):
                canvas.create_line(x1, y1, x2, y2, fill=accent, width=2)
        else:
            for x, y, r in ((28, 34, 14), (59, 20, 10), (65, 46, 8)):
                canvas.create_polygon(x, y-r, x+3, y-3, x+r, y, x+3, y+3, x, y+r,
                                      x-3, y+3, x-r, y, x-3, y-3, fill=accent, outline=color)

    def task_row(self, parent, task, compact=False):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=5)
        row.grid_columnconfigure(1, weight=1)
        mark = ctk.CTkCheckBox(row, text="", width=24, fg_color=PURPLE, hover_color=HOVER,
                               command=lambda: self.toggle_task(task))
        mark.grid(row=0, column=0, rowspan=2, padx=6)
        if task["completed"]:
            mark.select()
        ctk.CTkLabel(row, text=task["title"], anchor="w", font=ctk.CTkFont(weight="bold"),
                     text_color=MUTED if task["completed"] else ("gray15", "gray95")).grid(row=0, column=1, sticky="ew")
        due, late = self.due_label(task.get("due_date", ""))
        meta = f"{task.get('subject') or self.t('No subject')} · {due} · {self.t(task.get('priority', 'Normal'))}"
        ctk.CTkLabel(row, text=meta, anchor="w", text_color=RED if late else MUTED).grid(row=1, column=1, sticky="ew")
        if not compact:
            self.button(row, "Edit", lambda: self.task_dialog(task), width=65, height=28).grid(row=0, column=2, rowspan=2, padx=3)
            ctk.CTkButton(row, text="×", width=30, height=28, fg_color="transparent", text_color=RED,
                          command=lambda: self.delete_task(task)).grid(row=0, column=3, rowspan=2)

    def tasks_page(self):
        self.header("Tasks", action=True)
        tools = ctk.CTkFrame(self.body, fg_color="transparent")
        tools.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        tools.grid_columnconfigure(0, weight=1)
        self.search_var = tk.StringVar(master=self, value=self.filters["query"])
        self.search_entry = ctk.CTkEntry(tools, textvariable=self.search_var, placeholder_text=self.t("Search tasks"), height=36)
        self.search_entry.grid(row=0, column=0, columnspan=3, sticky="ew", padx=(0, 8))
        self.button(tools, "Clear", self.clear_filters, width=70).grid(row=0, column=3, sticky="e")
        subjects = sorted({t["subject"] for t in self.db.get_tasks() if t.get("subject")})
        if self.filters["subject"] not in subjects:
            self.filters["subject"] = ""
        menus = [("status", ["All", "Today", "This week", "Overdue", "Active", "Completed"]),
                 ("subject", ["", *subjects]), ("priority", ["Any priority", "High", "Normal", "Low"]),
                 ("sort", ["Deadline", "Subject", "Priority", "Title"])]
        for col, (key, choices) in enumerate(menus):
            display = (lambda v: v if v else self.t("All subjects")) if key == "subject" else None
            menu = self.menu(tools, choices, self.filters[key],
                             lambda value, k=key: self.set_filter(k, value), display=display, width=120)
            menu.grid(row=1, column=col, sticky="ew", padx=3, pady=8)
        self.hide_var = tk.BooleanVar(master=self, value=self.filters["hide"])
        ctk.CTkCheckBox(tools, text=self.t("Hide completed"), variable=self.hide_var, fg_color=PURPLE,
                        command=lambda: self.set_filter("hide", self.hide_var.get())).grid(row=2, column=0, columnspan=2, sticky="w")
        self.task_scroll = ctk.CTkScrollableFrame(self.body, fg_color=ALT, corner_radius=16)
        self.task_scroll.grid(row=2, column=0, sticky="nsew")
        self.body.grid_rowconfigure(2, weight=1)
        self.task_cards = {}
        self.task_count_label = None
        self.task_empty_label = None
        self.search_var.trace_add("write", self.queue_search)
        self.refresh_tasks()

    def queue_search(self, *_):
        self.filters["query"] = self.search_var.get()
        if self.search_job:
            self.after_cancel(self.search_job)
        self.search_job = self.after(160, self.finish_search)

    def finish_search(self):
        self.search_job = None
        if self.view == "Tasks":
            self.refresh_tasks()

    def set_filter(self, key, value):
        self.filters[key] = value
        if self.view == "Tasks":
            self.refresh_tasks()

    def clear_filters(self):
        self.filters.update(status="All", subject="", priority="Any priority", sort="Deadline", hide=False, query="")
        self.show_view("Tasks", force=True)

    def filtered_tasks(self):
        tasks = self.db.get_tasks()
        self._all_task_ids = {task["id"] for task in tasks}
        f = self.filters
        query = f["query"].strip().casefold()
        if query:
            tasks = [t for t in tasks if query in " ".join(str(t.get(k, "")) for k in
                     ("title", "subject", "description", "notes", "due_date")).casefold()]
        today = date.today()
        start = week_start(today, self.settings["first_day"])
        status = f["status"]
        if status == "Today":
            tasks = [t for t in tasks if not t["completed"] and t["due_date"] == today.isoformat()]
        elif status == "This week":
            tasks = [t for t in tasks if not t["completed"] and start.isoformat() <= t["due_date"] < (start + timedelta(days=7)).isoformat()]
        elif status == "Overdue":
            tasks = [t for t in tasks if not t["completed"] and t["due_date"] and t["due_date"] < today.isoformat()]
        elif status in ("Active", "Completed"):
            tasks = [t for t in tasks if bool(t["completed"]) == (status == "Completed")]
        if f["hide"]:
            tasks = [t for t in tasks if not t["completed"]]
        if f["subject"]:
            tasks = [t for t in tasks if t["subject"] == f["subject"]]
        if f["priority"] != "Any priority":
            tasks = [t for t in tasks if t["priority"] == f["priority"]]
        ranks = {"High": 0, "Normal": 1, "Low": 2}
        sorters = {"Deadline": lambda t: t["due_date"] or "9999", "Subject": lambda t: t["subject"].casefold(),
                   "Priority": lambda t: ranks.get(t["priority"], 1), "Title": lambda t: t["title"].casefold()}
        return sorted(tasks, key=lambda t: (bool(t["completed"]), sorters[f["sort"]](t)))

    def refresh_tasks(self):
        if self.view != "Tasks" or not self.task_scroll.winfo_exists():
            return
        tasks = self.filtered_tasks()
        if self.task_count_label is None or not self.task_count_label.winfo_exists():
            self.task_count_label = ctk.CTkLabel(self.task_scroll, text="", text_color=MUTED)
            self.task_count_label.pack(anchor="w", padx=12, pady=8)
        self.task_count_label.configure(text=self.t("Found: {count}", count=len(tasks)))

        if self.task_empty_label is None or not self.task_empty_label.winfo_exists():
            self.task_empty_label = ctk.CTkLabel(
                self.task_scroll,
                text=self.t("No tasks found") + "\n" + self.t("Change filters or add a task."),
                text_color=MUTED,
            )
        if tasks:
            self.task_empty_label.pack_forget()
        elif not self.task_empty_label.winfo_manager():
            self.task_empty_label.pack(pady=24)

        # Reuse cards when search and filters change. Only changed task content
        # is rebuilt; removed database rows are dropped from the cache.
        all_ids = getattr(self, "_all_task_ids", set())
        for task_id in list(self.task_cards):
            card, _signature = self.task_cards[task_id]
            if task_id not in all_ids:
                card.destroy()
                del self.task_cards[task_id]
            else:
                card.pack_forget()

        for task in tasks:
            task_id = task["id"]
            signature = tuple(task.get(key, "") for key in
                              ("title", "subject", "due_date", "priority", "completed",
                               "description", "notes"))
            cached = self.task_cards.get(task_id)
            if cached and cached[1] != signature:
                cached[0].destroy()
                del self.task_cards[task_id]
                cached = None
            if cached:
                card = cached[0]
            else:
                card = self.panel(self.task_scroll)
                self.task_row(card, task)
                details = [task["description"]] if task.get("description") else []
                if task.get("notes"):
                    details.append(self.t("Notes") + ": " + task["notes"])
                if details:
                    ctk.CTkLabel(card, text="\n".join(details), text_color=MUTED, justify="left",
                                 wraplength=650).pack(anchor="w", padx=48, pady=(0, 10))
                self.task_cards[task_id] = (card, signature)
            card.pack(fill="x", padx=5, pady=4)

    def calendar_page(self):
        self.header("Calendar", "Weekly schedule")
        nav = ctk.CTkFrame(self.body, fg_color="transparent")
        nav.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        def shift(amount):
            self.calendar_offset = 0 if amount == 0 else self.calendar_offset + amount
            self.show_view("Calendar", force=True)
        self.button(nav, "Previous", lambda: shift(-1), width=85).pack(side="left")
        self.button(nav, "Go to today", lambda: shift(0), width=105).pack(side="left", padx=6)
        self.button(nav, "Next", lambda: shift(1), width=75).pack(side="left")
        start = week_start(date.today(), self.settings["first_day"]) + timedelta(weeks=self.calendar_offset)
        end = start + timedelta(days=6)
        ctk.CTkLabel(nav, text=f"{start:%d.%m} – {end:%d.%m.%Y}",
                     font=ctk.CTkFont(size=17, weight="bold")).pack(side="right")
        grid = ctk.CTkFrame(self.body, fg_color="transparent")
        grid.grid(row=2, column=0, sticky="nsew")
        self.body.grid_rowconfigure(2, weight=1)
        grid.grid_rowconfigure(0, weight=1)
        tasks = self.db.get_tasks()
        for i in range(7):
            grid.grid_columnconfigure(i, weight=1, uniform="days")
            day = start + timedelta(days=i)
            panel = self.panel(grid)
            panel.grid(row=0, column=i, sticky="nsew", padx=2)
            name = WEEKDAYS[self.settings["language"]][day.weekday()]
            ctk.CTkLabel(panel, text=f"{name}\n{day:%d.%m}", text_color=PURPLE if day == date.today() else ("gray20", "gray90"),
                         font=ctk.CTkFont(weight="bold")).pack(pady=12)
            items = [task for task in tasks if task["due_date"] == day.isoformat()]
            if not items:
                ctk.CTkLabel(panel, text="—", text_color=MUTED).pack()
            for task in items[:7]:
                ctk.CTkButton(panel, text=("✓ " if task["completed"] else "• ") + task["title"],
                              width=65, height=32, fg_color="transparent", hover_color=ALT,
                              command=lambda t=task: self.task_dialog(t)).pack(fill="x", padx=3, pady=2)
            if len(items) > 7:
                ctk.CTkLabel(panel, text=self.t("+ {count} more", count=len(items)-7), text_color=MUTED).pack()

    def statistics_page(self):
        self.header("Study statistics")
        tasks = self.db.get_tasks()
        done = sum(bool(t["completed"]) for t in tasks)
        start = week_start(date.today(), self.settings["first_day"])
        end = start + timedelta(days=7)
        completed = sum(bool(t["completed"]) and start.isoformat() <= t["completed_at"][:10] < end.isoformat() for t in tasks)
        upcoming = sum(not t["completed"] and start.isoformat() <= t["due_date"] < end.isoformat() for t in tasks)
        cards = ctk.CTkFrame(self.body, fg_color="transparent")
        cards.grid(row=1, column=0, sticky="ew", pady=10)
        for i, (label, value, color) in enumerate((
            ("All completed", str(done), GREEN), ("Completed this week", str(completed), PURPLE),
            ("Focus this week", self.t("{minutes} min", minutes=self.db.get_focus_minutes_since(start.isoformat())), GOLD)
        )):
            cards.grid_columnconfigure(i, weight=1, uniform="stats")
            self.stat_card(cards, label, value, "", color).grid(row=0, column=i, sticky="ew", padx=4)
        panel = self.panel(self.body)
        panel.grid(row=2, column=0, sticky="ew", pady=10)
        ratio = done / len(tasks) if tasks else 0
        ctk.CTkLabel(panel, text=self.t("Overall progress"), font=ctk.CTkFont(size=19, weight="bold")).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(panel, text=f"{ratio:.0%}", text_color=PURPLE, font=ctk.CTkFont(size=32, weight="bold")).pack(anchor="w", padx=18)
        bar = ctk.CTkProgressBar(panel, progress_color=PURPLE)
        bar.pack(fill="x", padx=18, pady=(8, 18))
        self.animate_bar(bar, ratio)
        panel = self.panel(self.body)
        panel.grid(row=3, column=0, sticky="ew", pady=10)
        ctk.CTkLabel(panel, text=self.t("Weekly plan"), font=ctk.CTkFont(size=19, weight="bold")).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(panel, text=self.t("Upcoming this week: {count}", count=upcoming), text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 16))

    def focus_page(self):
        self.header("Focus timer")
        panel = self.panel(self.body)
        panel.grid(row=1, column=0, sticky="nsew")
        self.body.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(panel, text=self.t(self.phase), text_color=MUTED,
                     font=ctk.CTkFont(size=19, weight="bold")).pack(pady=(30, 0))
        self.timer_ring = tk.Canvas(panel, width=224, height=224, highlightthickness=0, bd=0)
        self.timer_ring.pack(pady=12)
        self.timer_ring.create_oval(12, 12, 212, 212, width=10, tags="track")
        self.timer_ring.create_arc(12, 12, 212, 212, start=90, style="arc",
                                   width=10, outline=PURPLE, tags="progress")
        self.timer_ring.create_text(112, 112, text=self.format_timer(),
                                    font=("Segoe UI", 30, "bold"), fill=PURPLE, tags="clock")
        self.draw_timer_ring()
        tasks = [t for t in self.db.get_tasks() if not t["completed"]]
        options = [(None, self.t("No task"))] + [(t["id"], f"{t['title']} · #{t['id']}") for t in tasks]
        ids = [item[0] for item in options]
        self.menu(panel, ids, self.focus_task_id, lambda value: setattr(self, "focus_task_id", value),
                  display=lambda value: dict(options)[value], width=270).pack(pady=12)
        buttons = ctk.CTkFrame(panel, fg_color="transparent")
        buttons.pack(pady=10)
        label = "Pause" if self.running else ("Resume" if self.remaining < self.total_seconds else "Start")
        self.timer_button = self.button(buttons, label, self.toggle_timer, width=110)
        self.timer_button.pack(side="left", padx=5)
        self.button(buttons, "Reset", self.reset_timer, width=100).pack(side="left", padx=5)
        self.button(panel, "Timer settings", lambda: self.show_view("Settings")).pack(pady=12)

    def draw_timer_ring(self):
        ring = self.timer_ring
        dark = ctk.get_appearance_mode() == "Dark"
        ring.configure(bg=SURFACE[1 if dark else 0])
        ring.itemconfigure("track", outline=LINE[1 if dark else 0])
        ring.itemconfigure("progress", extent=-359.9 * self.remaining / self.total_seconds,
                           state="normal" if self.remaining > 0 else "hidden")
        ring.itemconfigure("clock", text=self.format_timer())

    def format_timer(self):
        seconds = max(0, int(self.remaining + 0.999))
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    def toggle_timer(self):
        if self.running:
            self.remaining = max(0, self.deadline - time.monotonic())
            self.running = False
            if self.timer_job:
                self.after_cancel(self.timer_job)
                self.timer_job = None
        else:
            self.deadline = time.monotonic() + self.remaining
            self.running = True
            self.tick_timer()
        if self.view == "Focus" and self.timer_button.winfo_exists():
            self.timer_button.configure(text=self.t("Pause" if self.running else "Resume"))

    def tick_timer(self):
        if not self.running:
            return
        self.remaining = max(0, self.deadline - time.monotonic())
        if self.view == "Focus":
            self.draw_timer_ring()
        if self.remaining <= 0:
            self.running = False
            self.timer_job = None
            if self.phase == "Work":
                task_ids = {task["id"] for task in self.db.get_tasks()}
                task_id = self.focus_task_id if self.focus_task_id in task_ids else None
                self.db.record_focus_session(task_id, self.total_seconds // 60)
                self.phase = "Break"
                self.total_seconds = self.settings["break_minutes"] * 60
                title, message = "Session complete", "Time for a break."
            else:
                self.phase = "Work"
                self.total_seconds = self.settings["work_minutes"] * 60
                title, message = "Break complete", "Ready for another session?"
            self.remaining = self.total_seconds
            if self.view == "Focus":
                self.show_view("Focus", force=True)
            messagebox.showinfo(self.t(title), self.t(message), parent=self)
            return
        self.timer_job = self.after(1000, self.tick_timer)

    def reset_timer(self):
        if self.timer_job:
            self.after_cancel(self.timer_job)
        self.timer_job = None
        self.running = False
        self.phase = "Work"
        self.total_seconds = self.remaining = self.settings["work_minutes"] * 60
        if self.view == "Focus":
            self.show_view("Focus", force=True)

    def settings_page(self):
        self.header("Settings and data")
        panel = ctk.CTkScrollableFrame(self.body, fg_color=SURFACE, corner_radius=18,
                                       border_width=1, border_color=LINE)
        panel.grid(row=1, column=0, sticky="nsew")
        self.body.grid_rowconfigure(1, weight=1)
        def section(label):
            ctk.CTkLabel(panel, text=self.t(label), font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w", padx=18, pady=(14, 4))
        section("Language")
        self.menu(panel, ["ru", "en"], self.settings["language"], self.set_language,
                  display=lambda x: {"ru": "Русский", "en": "English"}[x]).pack(anchor="w", padx=18)
        section("Appearance")
        self.menu(panel, ["Dark", "Light", "System"], self.settings["appearance"], self.set_theme).pack(anchor="w", padx=18)
        section("Color theme")
        self.menu(panel, list(THEMES), self.settings["theme"], self.set_palette).pack(anchor="w", padx=18)
        self.motion_var = tk.BooleanVar(master=self, value=bool(self.settings["animations"]))
        ctk.CTkCheckBox(panel, text=self.t("Interface animations"), variable=self.motion_var,
                        fg_color=PURPLE, command=self.set_animations).pack(anchor="w", padx=18, pady=8)
        section("Deadline reminders")
        self.reminder_var = tk.BooleanVar(master=self, value=bool(self.settings["reminders"]))
        ctk.CTkCheckBox(panel, text=self.t("Show reminder popups"), variable=self.reminder_var,
                        fg_color=PURPLE, command=self.set_reminders).pack(anchor="w", padx=18, pady=6)
        self.menu(panel, [0, 1, 3], self.settings["reminder_days"], self.set_reminder_days,
                  display=lambda n: self.t({0: "On due date", 1: "One day before", 3: "Three days before"}[n])
                  ).pack(anchor="w", padx=18)
        section("Week starts on")
        self.menu(panel, ["Monday", "Sunday"], self.settings["first_day"], self.set_first_day).pack(anchor="w", padx=18)
        section("Timer settings")
        timer = ctk.CTkFrame(panel, fg_color="transparent")
        timer.pack(anchor="w", padx=18)
        self.work_entry = self.minute_entry(timer, "Work minutes", self.settings["work_minutes"])
        self.break_entry = self.minute_entry(timer, "Break minutes", self.settings["break_minutes"])
        self.button(timer, "Save settings", self.save_timer_settings).pack(side="left", padx=8, pady=16)
        section("Data and backups")
        actions = ctk.CTkFrame(panel, fg_color="transparent")
        actions.pack(anchor="w", padx=14, pady=(0, 16))
        for label, action in (("Export CSV", self.export_csv), ("Backup JSON", self.export_json), ("Restore JSON", self.import_json)):
            self.button(actions, label, action).pack(side="left", padx=4)

    def minute_entry(self, parent, label, value):
        group = ctk.CTkFrame(parent, fg_color="transparent")
        group.pack(side="left", padx=(0, 12))
        ctk.CTkLabel(group, text=self.t(label), text_color=MUTED).pack(anchor="w")
        entry = ctk.CTkEntry(group, width=85)
        entry.insert(0, str(value))
        entry.pack()
        return entry

    def save_timer_settings(self):
        try:
            work, rest = int(self.work_entry.get()), int(self.break_entry.get())
            if not (1 <= work <= 180 and 1 <= rest <= 180):
                raise ValueError
        except ValueError:
            messagebox.showwarning(self.t("Error"), self.t("Enter whole minutes from 1 to 180."), parent=self)
            return
        self.settings.update(work_minutes=work, break_minutes=rest)
        self.save_settings()
        if not self.running:
            self.reset_timer()
        messagebox.showinfo(self.t("Saved"), self.t("Timer settings"), parent=self)

    def set_language(self, language):
        self.settings["language"] = language
        self.save_settings()
        self._shell()
        self.show_view(self.view)

    def set_theme(self, theme):
        self.settings["appearance"] = theme
        ctk.set_appearance_mode(theme)
        if self.view == "Focus":
            self.draw_timer_ring()
        self.save_settings()

    def set_palette(self, name):
        if name == self.settings["theme"] or name not in THEMES:
            return
        self.settings["theme"] = name
        self.palette = apply_palette(name)
        self.configure(fg_color=BACKGROUND)
        self.save_settings()
        self.motion.cancel_all()
        self._shell()
        self.show_view(self.view)

    def set_animations(self):
        enabled = bool(self.motion_var.get())
        self.settings["animations"] = enabled
        self.motion.cancel_all()
        self.motion.enabled = self.animate and enabled
        self.save_settings()
        self.move_nav_indicator(self.view)

    def set_reminders(self):
        self.settings["reminders"] = bool(self.reminder_var.get())
        self.save_settings()
        if self.reminder_job:
            self.after_cancel(self.reminder_job)
            self.reminder_job = None
        if self.settings["reminders"] and self.notify:
            self.reminder_job = self.after(100, self.check_reminders)
        elif self.reminder_popup is not None:
            self.close_reminder()

    def set_reminder_days(self, days):
        self.settings["reminder_days"] = days
        self.save_settings()
        if self.notify and self.settings["reminders"]:
            if self.reminder_job:
                self.after_cancel(self.reminder_job)
            self.reminder_job = self.after(100, self.check_reminders)

    def check_reminders(self):
        self.reminder_job = None
        if not self.settings["reminders"]:
            return
        today = date.today()
        day = today.isoformat()
        seen = self.settings.get("reminder_seen", {})
        if not isinstance(seen, dict) or seen.get("day") != day:
            seen = {"day": day, "keys": []}
        keys = set(seen.get("keys", []))
        candidates = reminder_candidates(self.db.get_tasks(), today, self.settings["reminder_days"])
        fresh = [task for task in candidates if f"{task['id']}:{task['due_date']}" not in keys]
        if fresh:
            self.show_reminder(fresh)
            keys.update(f"{task['id']}:{task['due_date']}" for task in fresh)
            self.settings["reminder_seen"] = {"day": day, "keys": sorted(keys)}
            self.save_settings()
        if self.notify:
            self.reminder_job = self.after(60000, self.check_reminders)

    def close_reminder(self):
        if self.popup_job:
            self.after_cancel(self.popup_job)
            self.popup_job = None
        if self.reminder_popup is not None:
            self.reminder_popup.destroy()
            self.reminder_popup = None

    def show_reminder(self, tasks):
        self.close_reminder()
        popup = ctk.CTkToplevel(self)
        self.reminder_popup = popup
        popup.title(self.t("Deadline reminders"))
        popup.geometry(f"340x145+{max(0, self.winfo_screenwidth() - 365)}+{max(0, self.winfo_screenheight() - 210)}")
        popup.resizable(False, False)
        popup.attributes("-topmost", True)
        popup.protocol("WM_DELETE_WINDOW", self.close_reminder)
        ctk.CTkLabel(popup, text=self.t("Deadline reminders"), text_color=ACCENT,
                     font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w", padx=16, pady=(12, 2))
        message = tasks[0]["title"] if len(tasks) == 1 else self.t("{count} tasks need attention", count=len(tasks))
        ctk.CTkLabel(popup, text=message, wraplength=300).pack(anchor="w", padx=16)
        actions = ctk.CTkFrame(popup, fg_color="transparent")
        actions.pack(anchor="w", padx=12, pady=8)
        def open_tasks():
            self.close_reminder()
            self.deiconify()
            self.lift()
            self.show_view("Tasks")
        self.button(actions, "View tasks", open_tasks, height=28).pack(side="left", padx=4)
        self.button(actions, "Close", self.close_reminder, height=28, width=65).pack(side="left", padx=4)
        self.popup_job = self.after(12000, self.close_reminder)

    def set_first_day(self, day):
        self.settings["first_day"] = day
        self.save_settings()

    def export_csv(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")], initialfile="vc_study_tasks.csv")
        if not path:
            return
        fields = ["id", "title", "subject", "description", "due_date", "priority", "notes", "completed", "completed_at"]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(self.db.get_tasks())
            messagebox.showinfo(self.t("Saved"), str(path), parent=self)
        except OSError as exc:
            messagebox.showerror(self.t("Error"), str(exc), parent=self)

    def export_json(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                            filetypes=[("JSON", "*.json")], initialfile="vc_study_backup.json")
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(self.db.export_payload(), ensure_ascii=False, indent=2), encoding="utf-8")
            messagebox.showinfo(self.t("Saved"), str(path), parent=self)
        except OSError as exc:
            messagebox.showerror(self.t("Error"), str(exc), parent=self)

    def import_json(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("tasks"), list):
                raise ValueError("Invalid VC Study backup")
            if not messagebox.askyesno(self.t("Restore backup?"),
                                       self.t("Current tasks will be replaced. A backup will be saved first."), parent=self):
                return
            backup = self.settings_path.parent / f"vc_study_before_restore_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
            backup.write_text(json.dumps(self.db.export_payload(), ensure_ascii=False, indent=2), encoding="utf-8")
            self.db.restore_payload(payload)
            self.show_view("Dashboard", force=True)
            messagebox.showinfo(self.t("Restored"), str(backup), parent=self)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror(self.t("Error"), str(exc), parent=self)

    def task_dialog(self, task=None):
        if self.task_modal and self.task_modal.winfo_exists():
            self.task_modal.focus_set()
            return
        dialog = ctk.CTkToplevel(self)
        self.task_modal = dialog
        dialog.title(self.t("Edit") if task else self.t("New task"))
        dialog.geometry("510x650")
        dialog.minsize(430, 500)
        dialog.transient(self)
        panel = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        panel.pack(fill="both", expand=True, padx=12, pady=12)
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(panel, text=self.t("Task details"), font=ctk.CTkFont(size=23, weight="bold")).grid(row=0, column=0, sticky="w", pady=(4, 10))
        fields = {}
        for row, key, label in ((1, "title", "Title"), (3, "subject", "Subject")):
            ctk.CTkLabel(panel, text=self.t(label)).grid(row=row, column=0, sticky="w", pady=(6, 2))
            entry = ctk.CTkEntry(panel, height=36)
            entry.grid(row=row+1, column=0, sticky="ew")
            entry.insert(0, (task or {}).get(key, ""))
            fields[key] = entry
        try:
            due = parse_due_date((task or {}).get("due_date", ""))
        except ValueError:
            due = None
        selected = [due]
        ctk.CTkLabel(panel, text=self.t("Deadline")).grid(row=5, column=0, sticky="w", pady=(8, 2))
        def update_date(value):
            selected[0] = value
            date_button.configure(text=value.strftime("%d.%m.%Y") if value else self.t("No deadline"))
        def pick_date():
            DatePicker(dialog, selected[0], self.settings["language"], self.settings["first_day"], self.t,
                       update_date, palette=self.palette)
        date_button = self.button(panel, "Choose deadline", pick_date, height=36)
        date_button.grid(row=6, column=0, sticky="ew")
        update_date(due)
        ctk.CTkLabel(panel, text=self.t("Priority")).grid(row=7, column=0, sticky="w", pady=(8, 2))
        priority = [(task or {}).get("priority", "Normal")]
        self.menu(panel, ["Low", "Normal", "High"], priority[0], lambda value: priority.__setitem__(0, value)).grid(row=8, column=0, sticky="ew")
        boxes = {}
        for row, key, label in ((9, "description", "Description"), (11, "notes", "Notes")):
            ctk.CTkLabel(panel, text=self.t(label)).grid(row=row, column=0, sticky="w", pady=(8, 2))
            box = ctk.CTkTextbox(panel, height=70)
            box.grid(row=row+1, column=0, sticky="ew")
            box.insert("1.0", (task or {}).get(key, ""))
            boxes[key] = box
        def close():
            self.task_modal = None
            dialog.destroy()
        def save():
            title = fields["title"].get().strip()
            if not title:
                messagebox.showwarning(self.t("Title"), self.t("Title is required"), parent=dialog)
                fields["title"].focus_set()
                return
            data = {"title": title, "subject": fields["subject"].get().strip(),
                    "due_date": selected[0].isoformat() if selected[0] else "",
                    "priority": priority[0], **{key: box.get("1.0", "end").strip() for key, box in boxes.items()}}
            if task:
                self.db.update_task(task["id"], data)
            else:
                self.db.add_task(data)
            close()
            self.show_view(self.view, force=True)
        buttons = ctk.CTkFrame(panel, fg_color="transparent")
        buttons.grid(row=13, column=0, sticky="ew", pady=12)
        self.button(buttons, "Save", save).pack(side="left", padx=4)
        self.button(buttons, "Cancel", close).pack(side="left", padx=4)
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.grab_set()
        fields["title"].focus_set()
        return dialog

    def toggle_task(self, task):
        completed = not bool(task["completed"])
        self.db.set_completed(task["id"], completed)
        self.show_view(self.view, force=True)
        if completed:
            self.show_undo(task["id"])

    def show_undo(self, task_id):
        toast = self.panel(self.body)
        toast.place(relx=0.98, rely=0.98, anchor="se")
        ctk.CTkLabel(toast, text=self.t("Task completed")).pack(side="left", padx=12, pady=8)
        def undo():
            self.db.set_completed(task_id, False)
            toast.destroy()
            self.show_view(self.view, force=True)
        self.button(toast, "Undo", undo, width=70).pack(side="left", padx=(0, 8))
        self.after(5000, lambda: toast.destroy() if toast.winfo_exists() else None)

    def delete_task(self, task):
        if messagebox.askyesno(self.t("Delete task?"), self.t("Delete this task?"), parent=self):
            self.db.delete_task(task["id"])
            self.show_view(self.view, force=True)

    def on_close(self):
        self.motion.cancel_all()
        if self.search_job:
            self.after_cancel(self.search_job)
        if self.reminder_job:
            self.after_cancel(self.reminder_job)
        self.close_reminder()
        if self.timer_job:
            self.after_cancel(self.timer_job)
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    VCStudyApp().mainloop()
