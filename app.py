"""学时簿：运行 python app.py 打开桌面窗口。"""

import sqlite3
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

from records import Store, default_path, export_csv, totals

BG, INK, MUTED = "#f1f4f7", "#19324a", "#526779"
ACCENT, WHITE, LINE = "#086a67", "#ffffff", "#d4dfe5"
FONT = "Microsoft YaHei UI"


def label(parent, text, size=10, color=INK, bg=WHITE, bold=False):
    return tk.Label(
        parent,
        text=text,
        bg=bg,
        fg=color,
        anchor="w",
        font=(FONT, size, "bold" if bold else "normal"),
    )


class Editor(tk.Toplevel):
    def __init__(self, parent, save, entry=None):
        super().__init__(parent)
        self.save_callback = save
        self.title("编辑记录" if entry else "新增记录")
        self.configure(bg=WHITE, padx=22, pady=18)
        self.resizable(False, False)
        self.transient(parent)
        self.columnconfigure(0, weight=1)
        initial = (
            (entry.day, entry.course, entry.topic, str(entry.minutes))
            if entry
            else (date.today().isoformat(), "", "", "")
        )
        self.fields = []
        for index, (name, value) in enumerate(
            zip(
                ["学习日期（YYYY-MM-DD）", "课程", "学习内容", "学习时长（分钟）"],
                initial,
            )
        ):
            label(self, name).grid(row=index * 2, column=0, sticky="w", pady=(7, 3))
            field = ttk.Entry(self, width=40)
            field.insert(0, value)
            field.grid(row=index * 2 + 1, column=0, sticky="ew")
            self.fields.append(field)
        buttons = tk.Frame(self, bg=WHITE)
        buttons.grid(row=8, column=0, sticky="e", pady=(18, 0))
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(
            buttons, text="保存", style="Accent.TButton", command=self.submit
        ).pack(side="left")
        self.bind("<Return>", lambda _: self.submit())
        self.bind("<Escape>", lambda _: self.destroy())
        self.update_idletasks()
        self.geometry(
            f"+{parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_width()) // 2)}"
            f"+{parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_height()) // 2)}"
        )
        self.grab_set()
        self.fields[1].focus_set()

    def submit(self):
        try:
            self.save_callback(*(field.get() for field in self.fields))
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("无法保存", str(error), parent=self)
            return
        self.destroy()


class StudyApp:
    def __init__(self, root, store):
        self.root, self.store = root, store
        self.entries, self.active = [], ("", "", "")
        root.title("学时簿 · 学习时间记录与统计")
        root.geometry("1010x680")
        root.minsize(815, 565)
        root.configure(bg=BG)
        root.option_add("*Font", (FONT, 10))
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TButton", padding=(10, 5), background=WHITE, foreground=INK)
        style.configure("Accent.TButton", background=ACCENT, foreground=WHITE)
        style.map("Accent.TButton", background=[("active", "#075955")])
        style.configure(
            "Treeview",
            rowheight=32,
            font=(FONT, 10),
            background=WHITE,
            fieldbackground=WHITE,
            foreground=INK,
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            font=(FONT, 10, "bold"),
            background="#e8eff3",
            foreground=INK,
            padding=6,
        )
        style.map(
            "Treeview",
            background=[("selected", "#c2e6df")],
            foreground=[("selected", INK)],
        )

        top = tk.Frame(root, bg=INK, padx=22, pady=11)
        top.pack(fill="x")
        label(top, "学时簿", 17, WHITE, INK, True).pack(side="left")
        label(top, "学习时间记录与统计", 10, "#c6d6df", INK).pack(side="left", padx=15)
        ttk.Button(
            top, text="＋ 新增记录", style="Accent.TButton", command=self.edit
        ).pack(side="right")

        main = tk.Frame(root, bg=BG, padx=18, pady=12)
        main.pack(fill="both", expand=True)
        summary = tk.Frame(main, bg=BG)
        summary.pack(fill="x", pady=(0, 10))
        self.stats = []
        for i, name in enumerate(("总学习时长（分钟）", "记录条数", "课程数")):
            summary.columnconfigure(i, weight=1, uniform="stats")
            box = tk.Frame(summary, bg=WHITE, padx=16, pady=7)
            box.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
            label(box, name, 10, MUTED).pack(anchor="w")
            number = label(box, "0", 20, ACCENT, bold=True)
            number.pack(anchor="w")
            self.stats.append(number)

        filters = tk.Frame(main, bg=WHITE, padx=12, pady=8)
        filters.pack(fill="x", pady=(0, 10))
        self.course = ttk.Combobox(filters, state="readonly", width=17)
        self.start, self.end = (
            ttk.Entry(filters, width=13),
            ttk.Entry(filters, width=13),
        )
        for i, (text, field) in enumerate(
            (
                ("课程（留空为全部）", self.course),
                ("开始日期", self.start),
                ("结束日期", self.end),
            )
        ):
            label(filters, text, 9, MUTED).grid(row=0, column=i, sticky="w")
            field.grid(row=1, column=i, sticky="ew", padx=(0, 9))
            field.bind("<Return>", lambda _: self.apply())
        ttk.Button(filters, text="查询", command=self.apply).grid(
            row=1, column=3, padx=(2, 6)
        )
        ttk.Button(filters, text="重置", command=self.reset).grid(row=1, column=4)

        panels = tk.Frame(main, bg=BG)
        panels.pack(fill="both", expand=True)
        panels.columnconfigure(0, weight=1)
        panels.rowconfigure(0, weight=1)
        left = tk.Frame(panels, bg=WHITE, padx=11, pady=8)
        left.grid(row=0, column=0, sticky="nsew")
        tools = tk.Frame(left, bg=WHITE)
        tools.pack(fill="x", pady=(0, 8))
        label(tools, "学习记录", 13, bold=True).pack(side="left")
        self.actions = {}
        for text, cmd in (
            ("导出 CSV", self.export),
            ("删除", self.remove),
            ("编辑", self.edit_selected),
        ):
            btn = ttk.Button(tools, text=text, command=cmd)
            btn.pack(side="right", padx=(4, 0))
            self.actions[text] = btn
        table = tk.Frame(left, bg=WHITE)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            table,
            columns=("day", "course", "topic", "minutes"),
            show="headings",
            selectmode="browse",
            height=7,
        )
        for key, title, width, stretch in (
            ("day", "日期", 94, False),
            ("course", "课程", 120, True),
            ("topic", "学习内容", 180, True),
            ("minutes", "分钟", 48, False),
        ):
            self.tree.heading(key, text=title, anchor="w")
            self.tree.column(key, width=width, minwidth=42, stretch=stretch, anchor="w")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.buttons())
        self.tree.bind(
            "<Double-1>",
            lambda e: self.edit_selected() if self.tree.identify_row(e.y) else None,
        )
        self.tree.bind("<Return>", lambda _: self.edit_selected())

        right = tk.Frame(panels, bg=WHITE, padx=14, pady=12)
        right.grid(row=0, column=1, sticky="ns", padx=(10, 0))
        label(right, "课程时长分布", 13, bold=True).pack(anchor="w")
        label(right, "按分钟排序 · 前五门", 9, MUTED).pack(anchor="w")
        self.chart = tk.Canvas(
            right, width=172, height=210, bg=WHITE, highlightthickness=0
        )
        self.chart_font = font.Font(root=root, family=FONT, size=9)
        self.chart.pack(fill="both", expand=True, pady=(12, 0))
        self.chart.bind("<Configure>", lambda _: self.draw())
        self.status = label(main, "", 9, MUTED, BG)
        self.status.pack(fill="x", pady=(8, 0))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    def close(self):
        self.store.close()
        self.root.destroy()

    def refresh(self, filters=None):
        active = self.active if filters is None else filters
        rows = self.store.find(*active)
        self.entries, self.active = rows, active
        self.course.configure(values=["", *self.store.courses()])
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            self.tree.insert(
                "", "end", iid=str(r.id), values=(r.day, r.course, r.topic, r.minutes)
            )
        grouped = totals(rows)
        for widget, value in zip(
            self.stats, (sum(n for _, n in grouped), len(rows), len(grouped))
        ):
            widget.configure(text=str(value))
        self.draw()
        self.buttons()
        course, start, end = active
        scope = " · ".join(
            filter(
                None,
                (
                    course,
                    ("从 " + start) if start else "",
                    ("至 " + end) if end else "",
                ),
            )
        )
        hint = (
            f"共 {len(rows)} 条记录"
            if rows
            else ("暂无匹配记录" if scope else "点击右上角「新增记录」开始记录")
        )
        self.status.configure(text=f"{scope or '全部记录'}　│　{hint}")

    def draw(self):
        chart = self.chart
        chart.delete("all")
        groups = totals(self.entries)[:5]
        if not groups:
            chart.create_text(
                4, 10, text="暂无统计数据", anchor="nw", fill=MUTED, font=(FONT, 10)
            )
            return
        width = max(130, chart.winfo_width() - 8)
        for i, (name, minutes) in enumerate(groups):
            y = 6 + 46 * i
            available = width - self.chart_font.measure(str(minutes)) - 14
            caption = name
            if self.chart_font.measure(caption) > available:
                while caption and self.chart_font.measure(caption + "…") > available:
                    caption = caption[:-1]
                caption += "…"
            chart.create_text(
                3, y, text=caption, anchor="nw", fill=INK, font=self.chart_font
            )
            chart.create_text(
                width, y, text=str(minutes), anchor="ne", fill=MUTED, font=(FONT, 9)
            )
            chart.create_rectangle(3, y + 22, width, y + 29, fill="#e6eeed", outline="")
            chart.create_rectangle(
                3,
                y + 22,
                3 + (width - 3) * minutes / groups[0][1],
                y + 29,
                fill=ACCENT,
                outline="",
            )

    def buttons(self):
        selected = bool(self.tree.selection())
        for key in ("编辑", "删除"):
            self.actions[key].state(["!disabled" if selected else "disabled"])
        self.actions["导出 CSV"].state(["!disabled" if self.entries else "disabled"])

    def apply(self):
        try:
            self.refresh(
                (self.course.get(), self.start.get().strip(), self.end.get().strip())
            )
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("查询失败", str(error), parent=self.root)

    def reset(self):
        self.course.set("")
        self.start.delete(0, "end")
        self.end.delete(0, "end")
        self.apply()

    def edit(self, entry=None):
        def save(day, course, topic, minutes):
            self.store.save(day, course, topic, minutes, entry.id if entry else None)
            self.refresh()

        return Editor(self.root, save, entry)

    def selected(self):
        selection = self.tree.selection()
        return next(
            (r for r in self.entries if selection and str(r.id) == selection[0]), None
        )

    def edit_selected(self):
        if row := self.selected():
            return self.edit(row)

    def remove(self):
        row = self.selected()
        if row and messagebox.askyesno(
            "删除记录", f"删除「{row.course}」的记录：{row.topic}？", parent=self.root
        ):
            try:
                self.store.delete(row.id)
                self.refresh()
            except sqlite3.Error as error:
                messagebox.showerror("删除失败", str(error), parent=self.root)

    def export(self):
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="导出当前查询结果",
            defaultextension=".csv",
            filetypes=[("CSV 表格", "*.csv")],
            initialfile="学习记录.csv",
        )
        if path:
            try:
                export_csv(Path(path), self.entries)
                self.status.configure(
                    text=f"已导出 {len(self.entries)} 条记录：{Path(path).name}"
                )
            except (OSError, ValueError) as error:
                messagebox.showerror("导出失败", str(error), parent=self.root)


def main():
    root = tk.Tk()
    try:
        store = Store(default_path())
    except (sqlite3.Error, OSError) as error:
        messagebox.showerror("无法打开数据文件", str(error), parent=root)
        root.destroy()
        return
    StudyApp(root, store)
    root.mainloop()


if __name__ == "__main__":
    main()
