"""Learning log storage, validation and exports. No UI dependencies."""

import csv
import os
import sqlite3
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path


def default_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "StudyTime" / "records.db"


def valid_day(text: str) -> str:
    try:
        day = date.fromisoformat(text.strip())
        if day.isoformat() == text.strip():
            return day.isoformat()
    except ValueError:
        pass
    raise ValueError("请输入有效的日期，格式为 YYYY-MM-DD。")


@dataclass(frozen=True)
class Entry:
    day: str
    course: str
    topic: str
    minutes: int
    id: int


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY, day TEXT NOT NULL, course TEXT NOT NULL,
                topic TEXT NOT NULL, minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 1440)
            )""")

    def save(self, day, course, topic, minutes, entry_id=None):
        day = valid_day(day)
        course, topic = course.strip(), topic.strip()
        if not 1 <= len(course) <= 60 or not 1 <= len(topic) <= 240:
            raise ValueError("请填写课程（最多 60 字）和学习内容（最多 240 字）。")
        value = str(minutes).strip()
        if (
            not value.isascii()
            or not value.isdigit()
            or len(value) > 4
            or not 1 <= int(value) <= 1440
        ):
            raise ValueError("学习时长须为 1 至 1440 的整数，单位为分钟。")
        values = (day, course, topic, int(value))
        with self.db:
            if entry_id is None:
                return self.db.execute(
                    "INSERT INTO entries(day,course,topic,minutes) VALUES (?,?,?,?)",
                    values,
                ).lastrowid
            changed = self.db.execute(
                "UPDATE entries SET day=?,course=?,topic=?,minutes=? WHERE id=?",
                (*values, entry_id),
            )
            if not changed.rowcount:
                raise ValueError("记录已被删除，请刷新列表。")
        return entry_id

    def delete(self, entry_id):
        with self.db:
            self.db.execute("DELETE FROM entries WHERE id=?", (entry_id,))

    def courses(self):
        return [
            row[0]
            for row in self.db.execute(
                "SELECT DISTINCT course FROM entries ORDER BY course"
            )
        ]

    def find(self, course="", start="", end=""):
        start = valid_day(start) if start.strip() else ""
        end = valid_day(end) if end.strip() else ""
        if start and end and start > end:
            raise ValueError("开始日期不能晚于结束日期。")
        clauses, values = [], []
        for condition, value in (
            ("course=?", course),
            ("day>=?", start),
            ("day<=?", end),
        ):
            if value:
                clauses.append(condition)
                values.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        query = (
            "SELECT day,course,topic,minutes,id FROM entries"
            + where
            + " ORDER BY day DESC,id DESC"
        )
        return [Entry(*row) for row in self.db.execute(query, values)]

    def close(self):
        self.db.close()


def totals(entries):
    by_course = Counter()
    for entry in entries:
        by_course[entry.course] += entry.minutes
    return sorted(by_course.items(), key=lambda item: (-item[1], item[0]))


def spreadsheet_text(value):
    # Keep user-entered text literal when the CSV is opened in a spreadsheet.
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_csv(path: Path, entries):
    if path.suffix.lower() != ".csv":
        raise ValueError("导出文件须以 .csv 结尾。")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            writer = csv.writer(stream)
            writer.writerow(["日期", "课程", "学习内容", "分钟"])
            for entry in entries:
                writer.writerow(
                    [
                        entry.day,
                        spreadsheet_text(entry.course),
                        spreadsheet_text(entry.topic),
                        entry.minutes,
                    ]
                )
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
