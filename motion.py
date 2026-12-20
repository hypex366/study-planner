"""Short, cancellable Tk animations. No callbacks run while idle."""

import time
import tkinter as tk


class Motion:
    def __init__(self, root, enabled=True):
        self.root = root
        self.enabled = enabled
        self.jobs = {}

    def cancel(self, key):
        job = self.jobs.pop(key, None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass

    def cancel_all(self):
        for key in list(self.jobs):
            self.cancel(key)

    def tween(self, key, start, end, render, duration=180):
        self.cancel(key)
        if not self.enabled or duration <= 0 or start == end:
            render(end)
            return
        started = time.monotonic()

        def frame():
            self.jobs.pop(key, None)
            fraction = min(1.0, (time.monotonic() - started) * 1000 / duration)
            eased = 1 - (1 - fraction) ** 3
            try:
                render(start + (end - start) * eased)
                if fraction < 1:
                    self.jobs[key] = self.root.after(33, frame)
            except tk.TclError:
                pass

        frame()
