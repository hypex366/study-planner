import customtkinter as ctk
from tkinter import messagebox
from datetime import date, datetime, timedelta
from database import Database

# VC Study palette: dark graphite + purple accent.
PURPLE = "#8B5CF6"
PURPLE_HOVER = "#7445D8"
PURPLE_LIGHT = "#A78BFA"
DANGER = "#DC4545"
DANGER_HOVER = "#B83232"
WARNING = "#D97706"
MUTED_LIGHT = "#64748B"
MUTED_DARK = "#A1A1AA"

ctk.set_default_color_theme("blue")  # Individual widgets below use the VC Study palette.


def parse_due_date(value):
    """Accept common date formats and return a date or None for an empty value."""
    value = (value or "").strip()
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise ValueError("Enter a date like 2026-12-20 or 20.12.2026.")


def display_date(value):
    """Show a friendly relative deadline while keeping the actual date visible."""
    try:
        due = parse_due_date(value)
    except ValueError:
        return value or "No deadline"
    if due is None:
        return "No deadline"
    delta = (due - date.today()).days
    if delta < 0:
        relative = f"Overdue by {abs(delta)} day(s)"
    elif delta == 0:
        relative = "Today"
    elif delta == 1:
        relative = "Tomorrow"
    elif delta <= 6:
        relative = f"In {delta} days"
    else:
        relative = due.strftime("%d %b %Y")
    return f"{relative} · {due.strftime('%d.%m.%Y')}"


class VCStudyApp(ctk.CTk):
    FILTERS = ("All", "Today", "This week", "Active", "Completed")

    def __init__(self):
        super().__init__()
        self.title("VC Study")
        self.geometry("1120x760")
        self.minsize(850, 620)
        self.db = Database()
        self.current_filter = "All"
        self.search_var = ctk.StringVar()
        self.appearance_var = ctk.StringVar(value="System")
        self.filter_buttons = {}
        self._build_ui()
        self.refresh_tasks()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, corner_radius=0, width=220,
                               fg_color=("#F3F0FA", "#171421"))
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(7, weight=1)

        ctk.CTkLabel(sidebar, text="VC STUDY",
                     font=ctk.CTkFont(size=25, weight="bold"),
                     text_color=(PURPLE, PURPLE_LIGHT)).grid(
            row=0, column=0, padx=22, pady=(28, 4), sticky="w")
        ctk.CTkLabel(sidebar, text="Velocity Comfort Study",
                     text_color=(MUTED_LIGHT, MUTED_DARK)).grid(
            row=1, column=0, padx=22, pady=(0, 30), sticky="w")

        for row, label in enumerate(self.FILTERS, start=2):
            button = ctk.CTkButton(
                sidebar, text=label, anchor="w", height=38,
                corner_radius=9, border_width=1,
                command=lambda f=label: self.set_filter(f))
            button.grid(row=row, column=0, padx=14, pady=4, sticky="ew")
            self.filter_buttons[label] = button

        ctk.CTkLabel(sidebar, text="APPEARANCE",
                     font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=(MUTED_LIGHT, MUTED_DARK)).grid(
            row=8, column=0, padx=20, pady=(12, 6), sticky="w")
        ctk.CTkOptionMenu(
            sidebar, values=["System", "Light", "Dark"],
            variable=self.appearance_var, command=self.change_appearance,
            fg_color=PURPLE, button_color=PURPLE,
            button_hover_color=PURPLE_HOVER, height=36
        ).grid(row=9, column=0, padx=14, pady=(0, 20), sticky="ew")

        content = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        content.grid(row=0, column=1, sticky="nsew", padx=25, pady=24)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(4, weight=1)

        header = ctk.CTkFrame(content, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="My study tasks",
                     font=ctk.CTkFont(size=28, weight="bold")).grid(
            row=0, column=0, sticky="w")
        ctk.CTkButton(
            header, text="+ Add task", width=130, height=38,
            corner_radius=9, fg_color=PURPLE, hover_color=PURPLE_HOVER,
            command=self.add_task_dialog
        ).grid(row=0, column=1, sticky="e")

        # Compact dashboard: today, overdue, overall completion, next deadline.
        self.dashboard = ctk.CTkFrame(content, fg_color="transparent")
        self.dashboard.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        for col in range(4):
            self.dashboard.grid_columnconfigure(col, weight=1, uniform="stats")
        self.stat_values = {}
        stat_specs = [
            ("today", "DUE TODAY"),
            ("overdue", "OVERDUE"),
            ("progress", "COMPLETED"),
            ("next", "NEXT DEADLINE"),
        ]
        for col, (key, label) in enumerate(stat_specs):
            tile = ctk.CTkFrame(self.dashboard, corner_radius=12, border_width=1,
                                border_color=("#E4DDF2", "#332A45"))
            tile.grid(row=0, column=col, padx=(0 if col == 0 else 6, 0 if col == 3 else 6),
                      sticky="ew")
            ctk.CTkLabel(tile, text=label, font=ctk.CTkFont(size=10, weight="bold"),
                         text_color=(MUTED_LIGHT, MUTED_DARK)).pack(
                anchor="w", padx=12, pady=(11, 2))
            value = ctk.CTkLabel(tile, text="—", font=ctk.CTkFont(size=19, weight="bold"),
                                 text_color=(PURPLE, PURPLE_LIGHT))
            value.pack(anchor="w", padx=12, pady=(0, 11))
            self.stat_values[key] = value

        search_row = ctk.CTkFrame(content, fg_color="transparent")
        search_row.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        search_row.grid_columnconfigure(0, weight=1)
        search = ctk.CTkEntry(search_row, textvariable=self.search_var,
                              placeholder_text="Search tasks...", height=38,
                              corner_radius=9)
        search.grid(row=0, column=0, sticky="ew")
        search.bind("<KeyRelease>", lambda _event: self.refresh_tasks())
        ctk.CTkButton(search_row, text="Clear", width=62, height=38,
                      fg_color="transparent", border_width=1,
                      text_color=("gray20", "gray90"),
                      hover_color=("#E9E2F5", "#30283F"),
                      command=self.clear_search).grid(row=0, column=1, padx=(8, 0))

        self.summary = ctk.CTkLabel(content, text="", text_color=(MUTED_LIGHT, MUTED_DARK))
        self.summary.grid(row=3, column=0, sticky="w", pady=(0, 8))

        self.task_list = ctk.CTkScrollableFrame(content, label_text="",
                                                corner_radius=12)
        self.task_list.grid(row=4, column=0, sticky="nsew")
        self.task_list.grid_columnconfigure(0, weight=1)

    def change_appearance(self, value):
        ctk.set_appearance_mode(value)

    def clear_search(self):
        self.search_var.set("")
        self.refresh_tasks()

    def set_filter(self, value):
        self.current_filter = value
        self._update_filter_buttons()
        self.refresh_tasks()

    def _update_filter_buttons(self):
        for label, button in self.filter_buttons.items():
            active = label == self.current_filter
            button.configure(
                fg_color=PURPLE if active else "transparent",
                hover_color=PURPLE_HOVER if active else ("#E9E2F5", "#30283F"),
                text_color="white" if active else ("#282333", "#E7E2EF"),
                border_color=PURPLE if active else ("#D9D2E5", "#342B43")
            )

    def _all_tasks(self):
        return self.db.get_tasks()

    def _refresh_dashboard(self, all_tasks):
        today = date.today()
        active = [task for task in all_tasks if not task["completed"]]
        due_today = []
        overdue = []
        upcoming = []
        for task in active:
            try:
                due = parse_due_date(task.get("due_date", ""))
            except ValueError:
                due = None
            if due is None:
                continue
            if due == today:
                due_today.append(task)
            elif due < today:
                overdue.append(task)
            else:
                upcoming.append((due, task))
        completed = sum(1 for task in all_tasks if task["completed"])
        total = len(all_tasks)
        percent = round(completed / total * 100) if total else 0
        next_label = "None"
        if upcoming:
            next_due, _ = min(upcoming, key=lambda item: item[0])
            next_label = "Tomorrow" if (next_due - today).days == 1 else next_due.strftime("%d %b")
        self.stat_values["today"].configure(text=str(len(due_today)))
        self.stat_values["overdue"].configure(
            text=str(len(overdue)), text_color=(DANGER, "#FF7777") if overdue else (PURPLE, PURPLE_LIGHT))
        self.stat_values["progress"].configure(text=f"{percent}%")
        self.stat_values["next"].configure(text=next_label)

    def refresh_tasks(self):
        for widget in self.task_list.winfo_children():
            widget.destroy()

        all_tasks = self._all_tasks()
        self._refresh_dashboard(all_tasks)
        tasks = list(all_tasks)
        today = date.today()
        query = self.search_var.get().strip().lower()

        if self.current_filter == "Active":
            tasks = [task for task in tasks if not task["completed"]]
        elif self.current_filter == "Completed":
            tasks = [task for task in tasks if task["completed"]]
        elif self.current_filter == "Today":
            tasks = [task for task in tasks if not task["completed"] and self._due_on(task, today)]
        elif self.current_filter == "This week":
            week_end = today + timedelta(days=6 - today.weekday())
            tasks = [task for task in tasks if not task["completed"] and
                     self._due_between(task, today, week_end)]

        if query:
            tasks = [task for task in tasks if query in " ".join(
                str(task.get(key, "")) for key in ("title", "subject", "notes", "due_date", "priority")
            ).lower()]

        # Deadline-first sorting: dated tasks first, then nearest date, then priority.
        def sort_key(task):
            try:
                due = parse_due_date(task.get("due_date", ""))
            except ValueError:
                due = None
            priority_rank = {"High": 0, "Normal": 1, "Low": 2}.get(task.get("priority"), 1)
            return (bool(task["completed"]), due is None, due or date.max, priority_rank, -int(task["id"]))
        tasks.sort(key=sort_key)

        total = len(all_tasks)
        done = sum(1 for task in all_tasks if task["completed"])
        self.summary.configure(text=f"{len(tasks)} shown  ·  {done}/{total} completed  ·  Sorted by deadline")
        self._update_filter_buttons()

        if not tasks:
            empty_title = "You're all caught up!" if self.current_filter in ("Today", "This week") else "No tasks found"
            empty_hint = ("No unfinished tasks for this period." if self.current_filter in ("Today", "This week")
                          else "Add a task or try changing your search or filter.")
            ctk.CTkLabel(self.task_list, text=empty_title,
                         font=ctk.CTkFont(size=18, weight="bold")).grid(
                row=0, column=0, padx=15, pady=(35, 4))
            ctk.CTkLabel(self.task_list, text=empty_hint,
                         text_color=(MUTED_LIGHT, MUTED_DARK)).grid(
                row=1, column=0, padx=15, pady=(0, 35))
            return

        for index, task in enumerate(tasks):
            self._create_task_card(index, task)

    @staticmethod
    def _due_on(task, target):
        try:
            return parse_due_date(task.get("due_date", "")) == target
        except ValueError:
            return False

    @staticmethod
    def _due_between(task, start, end):
        try:
            due = parse_due_date(task.get("due_date", ""))
            return due is not None and start <= due <= end
        except ValueError:
            return False

    def _create_task_card(self, index, task):
        due = None
        try:
            due = parse_due_date(task.get("due_date", ""))
        except ValueError:
            pass
        is_overdue = bool(due and due < date.today() and not task["completed"])
        high_priority = task.get("priority") == "High" and not task["completed"]
        border_color = DANGER if is_overdue else PURPLE if high_priority else ("#E4DDF2", "#332A45")
        card = ctk.CTkFrame(self.task_list, corner_radius=12, border_width=1,
                            border_color=border_color)
        card.grid(row=index, column=0, sticky="ew", padx=4, pady=5)
        card.grid_columnconfigure(1, weight=1)
        checked = ctk.BooleanVar(value=bool(task["completed"]))
        ctk.CTkCheckBox(
            card, text="", variable=checked, width=24,
            checkbox_width=20, checkbox_height=20,
            fg_color=PURPLE, hover_color=PURPLE_HOVER,
            command=lambda task_id=task["id"], var=checked: self.toggle_task(task_id, var.get())
        ).grid(row=0, column=0, rowspan=2, padx=(12, 8), pady=12)

        title_text = task["title"] + ("  ✓" if task["completed"] else "")
        title_color = ("gray50", "gray60") if task["completed"] else (("#B83232", "#FF7777") if is_overdue else ("#282333", "#F4F0FA"))
        ctk.CTkLabel(card, text=title_text, anchor="w",
                     font=ctk.CTkFont(size=15, weight="bold" if not task["completed"] else "normal"),
                     text_color=title_color).grid(row=0, column=1, sticky="ew", padx=4, pady=(10, 0))

        subject = task.get("subject") or "No subject"
        deadline = display_date(task.get("due_date", ""))
        priority = task.get("priority") or "Normal"
        meta = f"{subject}  ·  {deadline}  ·  {priority} priority"
        meta_color = (DANGER, "#FF7777") if is_overdue else (MUTED_LIGHT, MUTED_DARK)
        ctk.CTkLabel(card, text=meta, anchor="w", text_color=meta_color).grid(
            row=1, column=1, sticky="ew", padx=4, pady=(0, 10))

        ctk.CTkButton(card, text="Edit", width=55, height=32,
                      fg_color=PURPLE, hover_color=PURPLE_HOVER,
                      command=lambda t=task: self.edit_task_dialog(t)).grid(
            row=0, column=2, rowspan=2, padx=5, pady=8)
        ctk.CTkButton(card, text="Delete", width=65, height=32,
                      fg_color=DANGER, hover_color=DANGER_HOVER,
                      command=lambda t=task: self.delete_task(t)).grid(
            row=0, column=3, rowspan=2, padx=(5, 12), pady=8)

    def toggle_task(self, task_id, completed):
        self.db.set_completed(task_id, completed)
        self.refresh_tasks()

    def add_task_dialog(self):
        self.task_dialog()

    def edit_task_dialog(self, task):
        self.task_dialog(task)

    def task_dialog(self, task=None):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Edit task" if task else "Add task")
        dialog.geometry("440x560")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        values = {
            "title": task["title"] if task else "",
            "subject": task.get("subject", "") if task else "",
            "due_date": task.get("due_date", "") if task else "",
            "priority": task.get("priority", "Normal") if task else "Normal",
            "notes": task.get("notes", "") if task else "",
        }
        fields = {}
        ctk.CTkLabel(dialog, text="Task details",
                     font=ctk.CTkFont(size=22, weight="bold")).pack(
            anchor="w", padx=24, pady=(22, 14))

        for key, label, placeholder in [
            ("title", "Task title *", "e.g. Review algebra"),
            ("subject", "Subject", "e.g. Mathematics"),
            ("due_date", "Deadline", "YYYY-MM-DD or 20.12.2026"),
        ]:
            ctk.CTkLabel(dialog, text=label).pack(anchor="w", padx=24, pady=(7, 3))
            entry = ctk.CTkEntry(dialog, placeholder_text=placeholder, height=36)
            entry.pack(fill="x", padx=24)
            entry.insert(0, values[key])
            fields[key] = entry

        ctk.CTkLabel(dialog, text="Priority").pack(anchor="w", padx=24, pady=(10, 3))
        priority = ctk.CTkOptionMenu(dialog, values=["Low", "Normal", "High"],
                                     fg_color=PURPLE, button_color=PURPLE,
                                     button_hover_color=PURPLE_HOVER)
        priority.set(values["priority"] if values["priority"] in ["Low", "Normal", "High"] else "Normal")
        priority.pack(fill="x", padx=24)

        ctk.CTkLabel(dialog, text="Notes").pack(anchor="w", padx=24, pady=(10, 3))
        notes = ctk.CTkTextbox(dialog, height=85, corner_radius=9)
        notes.pack(fill="both", expand=True, padx=24)
        notes.insert("1.0", values["notes"])

        def save():
            title = fields["title"].get().strip()
            if not title:
                messagebox.showwarning("Missing title", "Please enter a task title.", parent=dialog)
                return
            raw_date = fields["due_date"].get().strip()
            try:
                parsed_date = parse_due_date(raw_date)
            except ValueError:
                messagebox.showwarning(
                    "Invalid date",
                    "Use YYYY-MM-DD or DD.MM.YYYY (for example, 20.12.2026).",
                    parent=dialog)
                return
            due_date = parsed_date.isoformat() if parsed_date else ""
            data = {
                "title": title,
                "subject": fields["subject"].get().strip(),
                "due_date": due_date,
                "priority": priority.get(),
                "notes": notes.get("1.0", "end").strip(),
            }
            if task:
                self.db.update_task(task["id"], data)
            else:
                self.db.add_task(data)
            dialog.destroy()
            self.refresh_tasks()

        ctk.CTkButton(dialog, text="Save task", height=38, corner_radius=9,
                      fg_color=PURPLE, hover_color=PURPLE_HOVER,
                      command=save).pack(fill="x", padx=24, pady=18)

    def delete_task(self, task):
        if messagebox.askyesno("Delete task", f'Delete "{task["title"]}"?'):
            self.db.delete_task(task["id"])
            self.refresh_tasks()

    def on_close(self):
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    app = VCStudyApp()
    app.mainloop()
