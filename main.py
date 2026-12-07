import customtkinter as ctk
from tkinter import messagebox
from datetime import date
from database import Database

ctk.set_default_color_theme("blue")


class VCStudyApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("VC Study")
        self.geometry("980x680")
        self.minsize(780, 560)
        self.db = Database()
        self.current_filter = "All"
        self.search_var = ctk.StringVar()
        self.appearance_var = ctk.StringVar(value="System")
        self._build_ui()
        self.refresh_tasks()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, corner_radius=0, width=210)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_rowconfigure(7, weight=1)
        ctk.CTkLabel(sidebar, text="VC STUDY", font=ctk.CTkFont(size=25, weight="bold")).grid(
            row=0, column=0, padx=20, pady=(28, 5), sticky="w"
        )
        ctk.CTkLabel(sidebar, text="Velocity Comfort Study", text_color=("gray40", "gray70")).grid(
            row=1, column=0, padx=20, pady=(0, 28), sticky="w"
        )
        for row, label in enumerate(("All", "Active", "Completed"), start=2):
            ctk.CTkButton(sidebar, text=label, anchor="w", command=lambda f=label: self.set_filter(f)).grid(
                row=row, column=0, padx=14, pady=5, sticky="ew"
            )
        ctk.CTkLabel(sidebar, text="Appearance").grid(row=8, column=0, padx=20, pady=(10, 5), sticky="w")
        ctk.CTkOptionMenu(
            sidebar, values=["System", "Light", "Dark"], variable=self.appearance_var,
            command=ctk.set_appearance_mode
        ).grid(row=9, column=0, padx=14, pady=(0, 20), sticky="ew")

        content = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        content.grid(row=0, column=1, sticky="nsew", padx=24, pady=24)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(3, weight=1)

        header = ctk.CTkFrame(content, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="My study tasks", font=ctk.CTkFont(size=28, weight="bold")).grid(
            row=0, column=0, sticky="w"
        )
        ctk.CTkButton(header, text="+ Add task", width=120, command=self.add_task_dialog).grid(
            row=0, column=1, sticky="e"
        )

        search = ctk.CTkEntry(content, textvariable=self.search_var, placeholder_text="Search tasks...")
        search.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        search.bind("<KeyRelease>", lambda _event: self.refresh_tasks())

        self.summary = ctk.CTkLabel(content, text="", text_color=("gray40", "gray70"))
        self.summary.grid(row=2, column=0, sticky="w", pady=(0, 10))

        self.task_list = ctk.CTkScrollableFrame(content, label_text="")
        self.task_list.grid(row=3, column=0, sticky="nsew")
        self.task_list.grid_columnconfigure(0, weight=1)

    def set_filter(self, value):
        self.current_filter = value
        self.refresh_tasks()

    def refresh_tasks(self):
        for widget in self.task_list.winfo_children():
            widget.destroy()

        tasks = self.db.get_tasks()
        query = self.search_var.get().strip().lower()
        if self.current_filter == "Active":
            tasks = [task for task in tasks if not task["completed"]]
        elif self.current_filter == "Completed":
            tasks = [task for task in tasks if task["completed"]]
        if query:
            tasks = [task for task in tasks if query in " ".join(
                str(task.get(key, "")) for key in ("title", "subject", "notes", "due_date")
            ).lower()]

        total = len(self.db.get_tasks())
        done = sum(1 for task in self.db.get_tasks() if task["completed"])
        self.summary.configure(text=f"{len(tasks)} shown  •  {done}/{total} completed")

        if not tasks:
            ctk.CTkLabel(self.task_list, text="No tasks here yet. Add a task to get started.",
                         text_color=("gray40", "gray70")).grid(row=0, column=0, padx=15, pady=30)
            return

        for index, task in enumerate(tasks):
            card = ctk.CTkFrame(self.task_list)
            card.grid(row=index, column=0, sticky="ew", padx=4, pady=5)
            card.grid_columnconfigure(1, weight=1)
            checked = ctk.BooleanVar(value=bool(task["completed"]))
            ctk.CTkCheckBox(
                card, text="", variable=checked, width=24,
                command=lambda task_id=task["id"], var=checked: self.toggle_task(task_id, var.get())
            ).grid(row=0, column=0, rowspan=2, padx=(12, 8), pady=12)

            title_text = task["title"] + ("  ✓" if task["completed"] else "")
            ctk.CTkLabel(card, text=title_text, anchor="w",
                         font=ctk.CTkFont(size=15, weight="bold" if not task["completed"] else "normal"),
                         text_color=("gray50", "gray60") if task["completed"] else ("gray10", "gray90")
                         ).grid(row=0, column=1, sticky="ew", padx=4, pady=(10, 0))
            meta = " • ".join(x for x in [
                task.get("subject") or "No subject",
                task.get("due_date") or "No due date",
                task.get("priority") or "Normal"
            ] if x)
            ctk.CTkLabel(card, text=meta, anchor="w", text_color=("gray40", "gray70")).grid(
                row=1, column=1, sticky="ew", padx=4, pady=(0, 10)
            )
            ctk.CTkButton(card, text="Edit", width=55, command=lambda t=task: self.edit_task_dialog(t)).grid(
                row=0, column=2, rowspan=2, padx=5, pady=8
            )
            ctk.CTkButton(card, text="Delete", width=65, fg_color="#9b3d3d", hover_color="#7d2f2f",
                          command=lambda t=task: self.delete_task(t)).grid(
                row=0, column=3, rowspan=2, padx=(5, 12), pady=8
            )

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
        dialog.geometry("430x540")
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
        ctk.CTkLabel(dialog, text="Task details", font=ctk.CTkFont(size=22, weight="bold")).pack(
            anchor="w", padx=24, pady=(22, 14)
        )

        for key, label, placeholder in [
            ("title", "Task title *", "e.g. Review algebra"),
            ("subject", "Subject", "e.g. Mathematics"),
            ("due_date", "Due date (YYYY-MM-DD)", "e.g. 2026-12-20"),
        ]:
            ctk.CTkLabel(dialog, text=label).pack(anchor="w", padx=24, pady=(7, 3))
            entry = ctk.CTkEntry(dialog, placeholder_text=placeholder)
            entry.pack(fill="x", padx=24)
            entry.insert(0, values[key])
            fields[key] = entry

        ctk.CTkLabel(dialog, text="Priority").pack(anchor="w", padx=24, pady=(10, 3))
        priority = ctk.CTkOptionMenu(dialog, values=["Low", "Normal", "High"])
        priority.set(values["priority"] if values["priority"] in ["Low", "Normal", "High"] else "Normal")
        priority.pack(fill="x", padx=24)
        ctk.CTkLabel(dialog, text="Notes").pack(anchor="w", padx=24, pady=(10, 3))
        notes = ctk.CTkTextbox(dialog, height=90)
        notes.pack(fill="both", expand=True, padx=24)
        notes.insert("1.0", values["notes"])

        def save():
            title = fields["title"].get().strip()
            if not title:
                messagebox.showwarning("Missing title", "Please enter a task title.", parent=dialog)
                return
            due_date = fields["due_date"].get().strip()
            if due_date:
                try:
                    date.fromisoformat(due_date)
                except ValueError:
                    messagebox.showwarning("Invalid date", "Use YYYY-MM-DD for the due date.", parent=dialog)
                    return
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

        ctk.CTkButton(dialog, text="Save task", command=save).pack(fill="x", padx=24, pady=18)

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
