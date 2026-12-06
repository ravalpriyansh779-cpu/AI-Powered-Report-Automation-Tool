"""Tkinter desktop front-end. Package to .exe with: pyinstaller --onefile --noconsole app.py"""
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from report_engine import run_pipeline


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AI-Powered Report Automation Tool")
        self.geometry("640x520")
        self.src_type = tk.StringVar(value="csv")
        self.path = tk.StringVar()
        self.query = tk.StringVar(value="SELECT * FROM sales")
        self.key = tk.StringVar(value=os.getenv("OPENAI_API_KEY", ""))
        self.out = tk.StringVar(value=os.path.abspath("weekly_report.pdf"))
        self._build()

    def _build(self):
        pad = {"padx": 10, "pady": 4}
        f = ttk.LabelFrame(self, text="1. Data source")
        f.pack(fill="x", **pad)
        ttk.Radiobutton(f, text="CSV file", variable=self.src_type, value="csv").grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(f, text="SQL database (SQLite file / SQLAlchemy URL)", variable=self.src_type,
                        value="sql").grid(row=0, column=1, sticky="w")
        ttk.Entry(f, textvariable=self.path, width=60).grid(row=1, column=0, columnspan=2, padx=5, pady=4)
        ttk.Button(f, text="Browse", command=self.browse).grid(row=1, column=2)
        ttk.Label(f, text="SQL query:").grid(row=2, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.query, width=60).grid(row=2, column=1, columnspan=2, pady=4)

        k = ttk.LabelFrame(self, text="2. OpenAI API key (optional - leave blank for rule-based commentary)")
        k.pack(fill="x", **pad)
        ttk.Entry(k, textvariable=self.key, show="*", width=70).pack(padx=5, pady=4)

        o = ttk.LabelFrame(self, text="3. Output PDF")
        o.pack(fill="x", **pad)
        ttk.Entry(o, textvariable=self.out, width=60).grid(row=0, column=0, padx=5, pady=4)
        ttk.Button(o, text="Save as", command=self.save_as).grid(row=0, column=1)

        self.btn = ttk.Button(self, text="Generate Report", command=self.start)
        self.btn.pack(pady=8)
        self.log = tk.Text(self, height=12, state="disabled", bg="#f6f6f6")
        self.log.pack(fill="both", expand=True, **pad)

    def browse(self):
        types = [("CSV", "*.csv")] if self.src_type.get() == "csv" else [("SQLite", "*.db *.sqlite"), ("All", "*.*")]
        p = filedialog.askopenfilename(filetypes=types)
        if p:
            self.path.set(p)

    def save_as(self):
        p = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if p:
            self.out.set(p)

    def write(self, msg):
        self.after(0, self._write, msg)

    def _write(self, msg):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def start(self):
        if not self.path.get():
            messagebox.showwarning("Missing input", "Choose a data source first.")
            return
        self.btn.config(state="disabled")
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        try:
            src = ({"type": "csv", "path": self.path.get()} if self.src_type.get() == "csv"
                   else {"type": "sql", "db": self.path.get(), "query": self.query.get()})
            out = run_pipeline(src, self.out.get(), self.key.get().strip() or None, log=self.write)
            self.after(0, lambda: messagebox.showinfo("Done", f"Report saved:\n{out}"))
        except Exception as e:
            self.write(f"ERROR: {e}")
            self.after(0, lambda: messagebox.showerror("Error", str(e)))
        finally:
            self.after(0, lambda: self.btn.config(state="normal"))


if __name__ == "__main__":
    App().mainloop()
