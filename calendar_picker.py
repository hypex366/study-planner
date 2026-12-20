"""A modal month calendar for choosing a task deadline."""

import calendar
from datetime import date

import customtkinter as ctk

from i18n import MONTHS, WEEKDAYS
from themes import THEMES


class DatePicker(ctk.CTkToplevel):
    def __init__(self, parent, selected, language, first_day, translate, on_select, palette=None):
        super().__init__(parent)
        self.parent_dialog = parent
        self.language = language
        self.first_day = first_day
        self.t = translate
        self.on_select = on_select
        self.palette = palette or THEMES["Violet"]
        self.selected = selected
        self.cursor = selected or date.today()
        self.month = self.cursor.replace(day=1)
        self.title(self.t("Choose deadline"))
        self.geometry("360x360")
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.panel = ctk.CTkFrame(self, corner_radius=16)
        self.panel.pack(fill="both", expand=True, padx=12, pady=12)
        self.render()
        self.grab_set()
        self.focus_set()

    def change_month(self, delta):
        index = (self.month.year - 1) * 12 + self.month.month - 1 + delta
        if not 0 <= index < 9999 * 12:
            return
        year, month = divmod(index, 12)
        self.month = date(year + 1, month + 1, 1)
        self.cursor = self.month
        self.render()

    def render(self):
        for widget in self.panel.winfo_children():
            widget.destroy()
        header = ctk.CTkFrame(self.panel, fg_color="transparent")
        header.pack(fill="x", padx=8, pady=8)
        ctk.CTkButton(header, text="‹", width=32, fg_color=self.palette["primary"], hover_color=self.palette["hover"],
                      command=lambda: self.change_month(-1)).pack(side="left")
        title = f"{MONTHS[self.language][self.month.month - 1]} {self.month.year}"
        ctk.CTkLabel(header, text=title, font=ctk.CTkFont(size=17, weight="bold")).pack(side="left", expand=True)
        ctk.CTkButton(header, text="›", width=32, fg_color=self.palette["primary"], hover_color=self.palette["hover"],
                      command=lambda: self.change_month(1)).pack(side="right")
        grid = ctk.CTkFrame(self.panel, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=6)
        first = 6 if self.first_day == "Sunday" else 0
        for col in range(7):
            grid.grid_columnconfigure(col, weight=1, uniform="day")
            ctk.CTkLabel(grid, text=WEEKDAYS[self.language][(first + col) % 7],
                         font=ctk.CTkFont(size=11)).grid(row=0, column=col, pady=3)
        weeks = calendar.Calendar(first).monthdayscalendar(self.month.year, self.month.month)
        for row, week in enumerate(weeks, 1):
            grid.grid_rowconfigure(row, weight=1)
            for col, day in enumerate(week):
                if not day:
                    continue
                value = self.month.replace(day=day)
                chosen = value == self.selected or value == self.cursor
                button = ctk.CTkButton(grid, text=str(day), width=30, height=30,
                                       corner_radius=9, fg_color=self.palette["primary"] if chosen else "transparent",
                                       hover_color=self.palette["alt"] if not chosen else self.palette["hover"],
                                       text_color="white" if chosen else ("gray15", "gray95"),
                                       border_width=1 if value == date.today() else 0,
                                       command=lambda d=value: self.choose(d))
                button.grid(row=row, column=col, padx=1, pady=1, sticky="nsew")
        footer = ctk.CTkFrame(self.panel, fg_color="transparent")
        footer.pack(fill="x", padx=8, pady=8)
        ctk.CTkButton(footer, text=self.t("Today"), width=80, fg_color=self.palette["primary"], hover_color=self.palette["hover"],
                      command=lambda: self.choose(date.today())).pack(side="left")
        ctk.CTkButton(footer, text=self.t("No deadline"), width=90, fg_color="transparent",
                      border_width=1, command=lambda: self.choose(None)).pack(side="right")

    def choose(self, value):
        self.on_select(value)
        self.close()

    def close(self):
        self.destroy()
        if self.parent_dialog.winfo_exists():
            self.parent_dialog.grab_set()
