import csv
import tempfile
import unittest
from pathlib import Path

from records import Store, export_csv, totals


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "含 空格" / "records.db"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)

    def seed(self):
        a = self.store.save("2026-12-01", " Internet 应用开发 ", "复习 HTTP", "40")
        b = self.store.save("2026-12-02", "英语", "听力练习", 30)
        return a, b

    def test_edit_recalculates_and_filters(self):
        a, _ = self.seed()
        self.assertEqual(sum(n for _, n in totals(self.store.find())), 70)
        self.store.save("2026-12-01", "Internet 应用开发", "复习 HTTP", 55, a)
        self.assertEqual(sum(n for _, n in totals(self.store.find())), 85)
        self.assertEqual(totals(self.store.find("英语")), [("英语", 30)])

    def test_course_and_inclusive_dates(self):
        self.seed()
        self.store.save("2026-12-03", "英语", "阅读", 45)
        found = self.store.find("英语", "2026-12-02", "2026-12-02")
        self.assertEqual([row.topic for row in found], ["听力练习"])
        self.assertEqual(len(self.store.find(start="2026-12-02")), 2)
        self.assertEqual(len(self.store.find(end="2026-12-01")), 1)

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            self.store.find(start="2026-12-02", end="2026-12-01")

    def test_bad_record_is_not_saved(self):
        args = ["2026-11-01", "英语", "练习", 15]
        for index, value in [
            (0, "2026-11-31"),
            (1, " "),
            (2, ""),
            (3, "0"),
            (3, "-5"),
            (3, "1.5"),
            (3, "1441"),
        ]:
            fields = args.copy()
            fields[index] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.save(*fields)
        self.assertEqual(self.store.find(), [])

    def test_course_grouping_and_trim(self):
        self.seed()
        self.store.save("2026-12-01", "英语", "阅读", 40)
        self.assertEqual(
            totals(self.store.find()), [("英语", 70), ("Internet 应用开发", 40)]
        )

    def test_delete_removes_only_selected_record(self):
        a, b = self.seed()
        self.store.delete(a)
        self.assertEqual([r.id for r in self.store.find()], [b])
        self.assertEqual(self.store.courses(), ["英语"])

    def test_independent_connection_reads_saved_data(self):
        self.seed()
        second = Store(self.path)
        try:
            self.assertEqual(len(second.find()), 2)
        finally:
            second.close()

    def test_save_missing_id(self):
        with self.assertRaises(ValueError):
            self.store.save("2026-12-01", "英语", "阅读", 20, 99)
        self.assertEqual(self.store.find(), [])

    def test_export_only_filtered_rows(self):
        self.seed()
        self.store.save("2026-12-02", "英语", '阅读,"短篇"', 5)
        output = Path(self.tmp.name) / "导出.csv"
        export_csv(output, self.store.find("英语"))
        self.assertTrue(output.read_bytes().startswith(b"\xef\xbb\xbf"))
        with output.open(encoding="utf-8-sig", newline="") as stream:
            header, first, second = csv.reader(stream)
        self.assertEqual(header, ["日期", "课程", "学习内容", "分钟"])
        self.assertEqual(first[2], '阅读,"短篇"')
        self.assertEqual(second[1:], ["英语", "听力练习", "30"])

    def test_export_formula_like_content_as_text(self):
        self.store.save("2026-12-02", "=A1", "+10", 10)
        output = Path(self.tmp.name) / "导出.csv"
        export_csv(output, self.store.find())
        with output.open(encoding="utf-8-sig", newline="") as stream:
            row = list(csv.reader(stream))[1]
        self.assertEqual(row[1:3], ["'=A1", "'+10"])

    def test_empty_result_and_export_extension(self):
        self.assertEqual(totals(self.store.find("不存在")), [])
        with self.assertRaises(ValueError):
            export_csv(self.path, [])
        self.assertEqual(self.store.find(), [])
