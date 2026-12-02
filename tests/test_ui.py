import csv
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from app import StudyApp
from records import Store


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest("需要可用的 Tk 图形环境：" + str(error))
        self.addCleanup(self.root.destroy)
        self.store = Store(Path(self.tmp.name) / "ui.db")
        self.addCleanup(self.store.close)
        self.app = StudyApp(self.root, self.store)
        self.root.update()

    def fill(self, editor, fields):
        for field, text in zip(editor.fields, fields):
            field.delete(0, "end")
            field.insert(0, text)
        editor.submit()
        self.root.update()

    def test_record_edit_query_export_delete(self):
        for course, topic, minutes in [
            ("Internet 应用开发", "复习 HTTP", "40"),
            ("英语", "听力练习", "30"),
        ]:
            self.fill(self.app.edit(), ["2026-12-01", course, topic, minutes])
        self.assertEqual(self.app.stats[0].cget("text"), "70")
        selected = next(row for row in self.app.entries if row.course != "英语")
        self.app.tree.selection_set(str(selected.id))
        self.fill(
            self.app.edit_selected(),
            ["2026-12-01", selected.course, selected.topic, "55"],
        )
        self.assertEqual(self.app.stats[0].cget("text"), "85")
        self.app.course.set("英语")
        self.app.apply()
        self.assertEqual([w.cget("text") for w in self.app.stats], ["30", "1", "1"])
        path = Path(self.tmp.name) / "english.csv"
        with patch("app.filedialog.asksaveasfilename", return_value=str(path)):
            self.app.export()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(
                list(csv.reader(stream))[1:], [["2026-12-01", "英语", "听力练习", "30"]]
            )
        self.app.tree.selection_set(self.app.tree.get_children()[0])
        with patch("app.messagebox.askyesno", return_value=False):
            self.app.remove()
        self.assertEqual(len(self.app.entries), 1)
        with patch("app.messagebox.askyesno", return_value=True):
            self.app.remove()
        self.assertEqual(self.app.entries, [])
        self.assertTrue(self.app.actions["导出 CSV"].instate(["disabled"]))
        self.app.reset()
        self.assertEqual(self.app.stats[0].cget("text"), "55")

    def test_invalid_form_keeps_editor_and_data(self):
        editor = self.app.edit()
        with patch("app.messagebox.showerror") as alert:
            self.fill(editor, ["2026-12-01", "英语", "阅读", "0"])
            alert.assert_called_once()
        self.assertTrue(editor.winfo_exists())
        self.assertEqual(self.store.find(), [])
        editor.destroy()
