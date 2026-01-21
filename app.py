import sqlite3
import time
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Dict, Optional, Tuple


SUBJECTS = [
    "数学一",
    "英语一",
    "计算机组成原理",
    "操作系统",
    "计算机网络",
    "数据结构",
]


DB_PATH = Path(__file__).with_name("study.db")


def format_ts(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def parse_local_datetime(text: str) -> int:
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(text, fmt)
            return int(dt.timestamp())
        except ValueError:
            continue
    raise ValueError("时间格式应为 YYYY-MM-DD HH:MM 或 YYYY-MM-DD HH:MM:SS")


@dataclass
class Session:
    id: int
    subject: str
    start_ts: int
    end_ts: Optional[int]


class StudyTimerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("11408 学习计时")

        self.conn = sqlite3.connect(str(DB_PATH))
        self.conn.row_factory = sqlite3.Row
        self._init_db()

        self.daily_goal_minutes = self._get_setting_int("daily_goal_minutes", 240)
        self.weekly_goal_minutes = self._get_setting_int("weekly_goal_minutes", 1500)

        daily_goal_seconds = max(0, int(self.daily_goal_minutes)) * 60
        weekly_goal_seconds = max(0, int(self.weekly_goal_minutes)) * 60
        self.daily_goal_var = tk.StringVar(value=format_duration(daily_goal_seconds) if daily_goal_seconds > 0 else "未设置")
        self.weekly_goal_var = tk.StringVar(
            value=format_duration(weekly_goal_seconds) if weekly_goal_seconds > 0 else "未设置"
        )
        self.today_progress_var = tk.StringVar(value="00:00:00")
        self.week_progress_var = tk.StringVar(value="00:00:00")
        self.today_goal_status_var = tk.StringVar(value="未达标" if daily_goal_seconds > 0 else "未设置")
        self.today_checkin_var = tk.StringVar(value="未打卡")
        self.streak_var = tk.StringVar(value="0天")
        self.best_streak_var = tk.StringVar(value="0天")

        self.subject_var = tk.StringVar(value=SUBJECTS[0])
        self.current_label_var = tk.StringVar(value="未开始计时")

        self.today_vars: Dict[str, tk.StringVar] = {s: tk.StringVar(value="00:00:00") for s in SUBJECTS}
        self.week_vars: Dict[str, tk.StringVar] = {s: tk.StringVar(value="00:00:00") for s in SUBJECTS}
        self.today_total_var = tk.StringVar(value="00:00:00")
        self.week_total_var = tk.StringVar(value="00:00:00")

        self.current_session_id: Optional[int] = None
        self.current_subject: Optional[str] = None
        self.current_start_ts: Optional[int] = None

        self.last_auto_refresh_ts = 0

        self._build_ui()
        self._load_current_session()
        self.refresh_all()
        self._tick()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _init_db(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                start_ts INTEGER NOT NULL,
                end_ts INTEGER
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('daily_goal_minutes', '240')")
        cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('weekly_goal_minutes', '1500')")

        cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start_ts)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_subject_start ON sessions(subject, start_ts)")
        self.conn.commit()

    def _get_setting_int(self, key: str, default: int) -> int:
        cur = self.conn.cursor()
        row = cur.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return int(row["value"])
        except (TypeError, ValueError):
            return default

    def _set_setting_int(self, key: str, value: int) -> None:
        cur = self.conn.cursor()
        cur.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (key, str(int(value))))
        self.conn.commit()

    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="x")

        ttk.Label(top, text="科目").grid(row=0, column=0, sticky="w")
        subject_combo = ttk.Combobox(
            top,
            values=SUBJECTS,
            textvariable=self.subject_var,
            state="readonly",
            width=18,
        )
        subject_combo.grid(row=0, column=1, sticky="w", padx=(6, 12))

        ttk.Button(top, text="开始", command=self.start_session).grid(row=0, column=2, sticky="w")
        ttk.Button(top, text="结束", command=self.stop_session).grid(row=0, column=3, sticky="w", padx=(6, 0))
        ttk.Button(top, text="手动补录", command=self.open_manual_add_window).grid(
            row=0, column=4, sticky="w", padx=(12, 0)
        )
        ttk.Button(top, text="刷新", command=self.refresh_all).grid(row=0, column=5, sticky="w", padx=(6, 0))
        ttk.Button(top, text="目标设置", command=self.open_goal_setting_window).grid(
            row=0, column=6, sticky="w", padx=(6, 0)
        )

        ttk.Label(top, textvariable=self.current_label_var).grid(
            row=1, column=0, columnspan=7, sticky="w", pady=(8, 0)
        )

        stats = ttk.LabelFrame(self.root, text="统计", padding=10)
        stats.pack(fill="x", padx=10)

        today_frame = ttk.Frame(stats)
        week_frame = ttk.Frame(stats)
        goal_frame = ttk.Frame(stats)
        today_frame.pack(side="left", fill="both", expand=True, padx=(0, 20))
        week_frame.pack(side="left", fill="both", expand=True)
        goal_frame.pack(side="left", fill="both", expand=True, padx=(20, 0))

        ttk.Label(today_frame, text="今天").grid(row=0, column=0, sticky="w")
        ttk.Label(today_frame, text="用时").grid(row=0, column=1, sticky="e")

        ttk.Label(week_frame, text="本周(周一开始)").grid(row=0, column=0, sticky="w")
        ttk.Label(week_frame, text="用时").grid(row=0, column=1, sticky="e")

        ttk.Label(goal_frame, text="目标&打卡").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(goal_frame, text="每日目标").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Label(goal_frame, textvariable=self.daily_goal_var).grid(row=1, column=1, sticky="e", pady=(6, 0))

        ttk.Label(goal_frame, text="今日进度").grid(row=2, column=0, sticky="w")
        ttk.Label(goal_frame, textvariable=self.today_progress_var).grid(row=2, column=1, sticky="e")

        ttk.Label(goal_frame, text="今日达标").grid(row=3, column=0, sticky="w")
        ttk.Label(goal_frame, textvariable=self.today_goal_status_var).grid(row=3, column=1, sticky="e")

        ttk.Label(goal_frame, text="今日打卡").grid(row=4, column=0, sticky="w")
        ttk.Label(goal_frame, textvariable=self.today_checkin_var).grid(row=4, column=1, sticky="e")

        ttk.Label(goal_frame, text="连续打卡").grid(row=5, column=0, sticky="w")
        ttk.Label(goal_frame, textvariable=self.streak_var).grid(row=5, column=1, sticky="e")

        ttk.Label(goal_frame, text="最长连续").grid(row=6, column=0, sticky="w")
        ttk.Label(goal_frame, textvariable=self.best_streak_var).grid(row=6, column=1, sticky="e")

        ttk.Separator(goal_frame, orient="horizontal").grid(row=7, column=0, columnspan=2, sticky="ew", pady=6)

        ttk.Label(goal_frame, text="每周目标").grid(row=8, column=0, sticky="w")
        ttk.Label(goal_frame, textvariable=self.weekly_goal_var).grid(row=8, column=1, sticky="e")

        ttk.Label(goal_frame, text="本周进度").grid(row=9, column=0, sticky="w")
        ttk.Label(goal_frame, textvariable=self.week_progress_var).grid(row=9, column=1, sticky="e")

        goal_frame.columnconfigure(1, weight=1)

        for idx, subject in enumerate(SUBJECTS, start=1):
            ttk.Label(today_frame, text=subject).grid(row=idx, column=0, sticky="w")
            ttk.Label(today_frame, textvariable=self.today_vars[subject]).grid(row=idx, column=1, sticky="e")

            ttk.Label(week_frame, text=subject).grid(row=idx, column=0, sticky="w")
            ttk.Label(week_frame, textvariable=self.week_vars[subject]).grid(row=idx, column=1, sticky="e")

        last_row = len(SUBJECTS) + 1
        ttk.Separator(today_frame, orient="horizontal").grid(row=last_row, column=0, columnspan=2, sticky="ew", pady=6)
        ttk.Separator(week_frame, orient="horizontal").grid(row=last_row, column=0, columnspan=2, sticky="ew", pady=6)

        ttk.Label(today_frame, text="合计").grid(row=last_row + 1, column=0, sticky="w")
        ttk.Label(today_frame, textvariable=self.today_total_var).grid(row=last_row + 1, column=1, sticky="e")

        ttk.Label(week_frame, text="合计").grid(row=last_row + 1, column=0, sticky="w")
        ttk.Label(week_frame, textvariable=self.week_total_var).grid(row=last_row + 1, column=1, sticky="e")

        records = ttk.LabelFrame(self.root, text="记录", padding=10)
        records.pack(fill="both", expand=True, padx=10, pady=10)

        record_btns = ttk.Frame(records)
        record_btns.pack(fill="x", pady=(0, 8))

        ttk.Button(record_btns, text="删除选中", command=self.delete_selected).pack(side="left")

        columns = ("subject", "start", "end", "duration")
        self.tree = ttk.Treeview(records, columns=columns, show="headings", height=12)
        self.tree.heading("subject", text="科目")
        self.tree.heading("start", text="开始")
        self.tree.heading("end", text="结束")
        self.tree.heading("duration", text="时长")
        self.tree.column("subject", width=140, anchor="w")
        self.tree.column("start", width=140, anchor="w")
        self.tree.column("end", width=140, anchor="w")
        self.tree.column("duration", width=90, anchor="e")

        scrollbar = ttk.Scrollbar(records, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")

    def _load_current_session(self) -> None:
        cur = self.conn.cursor()
        row = cur.execute(
            "SELECT id, subject, start_ts FROM sessions WHERE end_ts IS NULL ORDER BY start_ts DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return
        self.current_session_id = int(row["id"])
        self.current_subject = str(row["subject"])
        self.current_start_ts = int(row["start_ts"])

    def _tick(self) -> None:
        now_ts = int(time.time())
        if self.current_session_id is not None and self.current_start_ts is not None and self.current_subject is not None:
            elapsed = now_ts - self.current_start_ts
            self.current_label_var.set(
                f"进行中：{self.current_subject} | 开始 {format_ts(self.current_start_ts)} | 已学习 {format_duration(elapsed)}"
            )
            if now_ts - self.last_auto_refresh_ts >= 30:
                self.refresh_all(now_ts=now_ts)
                self.last_auto_refresh_ts = now_ts
        else:
            self.current_label_var.set("未开始计时")

        self.root.after(1000, self._tick)

    def start_session(self) -> None:
        subject = self.subject_var.get().strip()
        if not subject:
            messagebox.showwarning("提示", "请选择科目")
            return

        if self.current_session_id is not None:
            ok = messagebox.askyesno("提示", "当前有正在计时的学习，是否先结束当前，再开始新的？")
            if not ok:
                return
            self._stop_session_internal(int(time.time()))

        now_ts = int(time.time())
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO sessions(subject, start_ts, end_ts) VALUES (?, ?, NULL)",
            (subject, now_ts),
        )
        self.conn.commit()

        self.current_session_id = int(cur.lastrowid)
        self.current_subject = subject
        self.current_start_ts = now_ts
        self.refresh_all(now_ts=now_ts)

    def stop_session(self) -> None:
        if self.current_session_id is None:
            messagebox.showinfo("提示", "当前没有正在计时的学习")
            return
        now_ts = int(time.time())
        self._stop_session_internal(now_ts)
        self.refresh_all(now_ts=now_ts)

    def _stop_session_internal(self, now_ts: int) -> None:
        if self.current_session_id is None:
            return

        cur = self.conn.cursor()
        cur.execute(
            "UPDATE sessions SET end_ts = ? WHERE id = ? AND end_ts IS NULL",
            (now_ts, int(self.current_session_id)),
        )
        self.conn.commit()

        self.current_session_id = None
        self.current_subject = None
        self.current_start_ts = None

    def open_manual_add_window(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("手动补录")
        win.transient(self.root)

        container = ttk.Frame(win, padding=12)
        container.pack(fill="both", expand=True)

        now = datetime.now().replace(second=0, microsecond=0)
        start_default = now - timedelta(hours=1)

        subject_var = tk.StringVar(value=self.subject_var.get() or SUBJECTS[0])
        start_var = tk.StringVar(value=start_default.strftime("%Y-%m-%d %H:%M"))
        end_var = tk.StringVar(value=now.strftime("%Y-%m-%d %H:%M"))

        ttk.Label(container, text="科目").grid(row=0, column=0, sticky="w")
        ttk.Combobox(container, values=SUBJECTS, textvariable=subject_var, state="readonly", width=22).grid(
            row=0, column=1, sticky="ew", padx=(8, 0)
        )

        ttk.Label(container, text="开始").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(container, textvariable=start_var, width=24).grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(10, 0))

        ttk.Label(container, text="结束").grid(row=2, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(container, textvariable=end_var, width=24).grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=(10, 0))

        def on_save() -> None:
            try:
                start_ts = parse_local_datetime(start_var.get())
                end_ts = parse_local_datetime(end_var.get())
            except ValueError as e:
                messagebox.showerror("格式错误", str(e), parent=win)
                return

            if end_ts <= start_ts:
                messagebox.showerror("提示", "结束时间必须晚于开始时间", parent=win)
                return

            subject = subject_var.get().strip()
            if not subject:
                messagebox.showerror("提示", "请选择科目", parent=win)
                return

            cur = self.conn.cursor()
            cur.execute(
                "INSERT INTO sessions(subject, start_ts, end_ts) VALUES (?, ?, ?)",
                (subject, start_ts, end_ts),
            )
            self.conn.commit()

            self.refresh_all(now_ts=int(time.time()))
            win.destroy()

        btns = ttk.Frame(container)
        btns.grid(row=3, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(btns, text="保存", command=on_save).pack(side="right")
        ttk.Button(btns, text="取消", command=win.destroy).pack(side="right", padx=(0, 8))

        container.columnconfigure(1, weight=1)

    def open_goal_setting_window(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("目标设置")
        win.transient(self.root)

        container = ttk.Frame(win, padding=12)
        container.pack(fill="both", expand=True)

        daily_var = tk.StringVar(value=str(int(self.daily_goal_minutes)))
        weekly_var = tk.StringVar(value=str(int(self.weekly_goal_minutes)))

        ttk.Label(container, text="每日目标(分钟)").grid(row=0, column=0, sticky="w")
        ttk.Entry(container, textvariable=daily_var, width=24).grid(row=0, column=1, sticky="ew", padx=(8, 0))

        ttk.Label(container, text="每周目标(分钟)").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(container, textvariable=weekly_var, width=24).grid(
            row=1, column=1, sticky="ew", padx=(8, 0), pady=(10, 0)
        )

        def on_save() -> None:
            try:
                daily = int(daily_var.get().strip() or "0")
                weekly = int(weekly_var.get().strip() or "0")
            except ValueError:
                messagebox.showerror("提示", "请输入整数分钟数", parent=win)
                return

            if daily < 0 or weekly < 0:
                messagebox.showerror("提示", "目标分钟数不能为负数", parent=win)
                return

            self.daily_goal_minutes = daily
            self.weekly_goal_minutes = weekly
            self._set_setting_int("daily_goal_minutes", daily)
            self._set_setting_int("weekly_goal_minutes", weekly)

            self.refresh_all(now_ts=int(time.time()))
            win.destroy()

        btns = ttk.Frame(container)
        btns.grid(row=2, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(btns, text="保存", command=on_save).pack(side="right")
        ttk.Button(btns, text="取消", command=win.destroy).pack(side="right", padx=(0, 8))

        container.columnconfigure(1, weight=1)

    def delete_selected(self) -> None:
        items = list(self.tree.selection())
        if not items:
            messagebox.showinfo("提示", "请选择要删除的记录")
            return

        ok = messagebox.askyesno("确认", f"确定删除选中的 {len(items)} 条记录吗？")
        if not ok:
            return

        ids = [int(i) for i in items]
        cur = self.conn.cursor()
        cur.executemany("DELETE FROM sessions WHERE id = ?", [(i,) for i in ids])
        self.conn.commit()

        if self.current_session_id is not None and int(self.current_session_id) in ids:
            self.current_session_id = None
            self.current_subject = None
            self.current_start_ts = None

        self.refresh_all(now_ts=int(time.time()))

    def refresh_all(self, now_ts: Optional[int] = None) -> None:
        if now_ts is None:
            now_ts = int(time.time())
        self._refresh_stats(now_ts)
        self._refresh_sessions(now_ts)

    def _refresh_sessions(self, now_ts: int) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

        cur = self.conn.cursor()
        rows = cur.execute(
            "SELECT id, subject, start_ts, end_ts FROM sessions ORDER BY start_ts DESC LIMIT 200"
        ).fetchall()

        for row in rows:
            start_ts = int(row["start_ts"])
            end_ts = row["end_ts"]
            end_ts_int = int(end_ts) if end_ts is not None else None
            duration = (end_ts_int if end_ts_int is not None else now_ts) - start_ts

            start_str = format_ts(start_ts)
            end_str = format_ts(end_ts_int) if end_ts_int is not None else ""
            duration_str = format_duration(duration)

            self.tree.insert(
                "",
                "end",
                iid=str(int(row["id"])),
                values=(str(row["subject"]), start_str, end_str, duration_str),
            )

    def _refresh_stats(self, now_ts: int) -> None:
        start_day, end_day = self._day_range(datetime.now())
        start_week, end_week = self._week_range(datetime.now())

        today_totals = self._query_totals(start_day, end_day, now_ts)
        week_totals = self._query_totals(start_week, end_week, now_ts)

        today_total_seconds = 0
        week_total_seconds = 0

        for subject in SUBJECTS:
            s1 = int(today_totals.get(subject, 0))
            s2 = int(week_totals.get(subject, 0))
            today_total_seconds += s1
            week_total_seconds += s2
            self.today_vars[subject].set(format_duration(s1))
            self.week_vars[subject].set(format_duration(s2))

        self.today_total_var.set(format_duration(today_total_seconds))
        self.week_total_var.set(format_duration(week_total_seconds))

        daily_goal_seconds = max(0, int(self.daily_goal_minutes)) * 60
        weekly_goal_seconds = max(0, int(self.weekly_goal_minutes)) * 60

        self.daily_goal_var.set(format_duration(daily_goal_seconds) if daily_goal_seconds > 0 else "未设置")
        self.weekly_goal_var.set(format_duration(weekly_goal_seconds) if weekly_goal_seconds > 0 else "未设置")

        if daily_goal_seconds > 0:
            pct = (today_total_seconds * 100.0) / float(daily_goal_seconds)
            self.today_progress_var.set(f"{format_duration(today_total_seconds)} ({pct:.0f}%)")
            self.today_goal_status_var.set("已达标" if today_total_seconds >= daily_goal_seconds else "未达标")
        else:
            self.today_progress_var.set(format_duration(today_total_seconds))
            self.today_goal_status_var.set("未设置")

        if weekly_goal_seconds > 0:
            pct = (week_total_seconds * 100.0) / float(weekly_goal_seconds)
            self.week_progress_var.set(f"{format_duration(week_total_seconds)} ({pct:.0f}%)")
        else:
            self.week_progress_var.set(format_duration(week_total_seconds))

        today_checked, streak, best_streak = self._compute_checkin_streaks(now_ts)
        self.today_checkin_var.set("已打卡" if today_checked else "未打卡")
        self.streak_var.set(f"{streak}天")
        self.best_streak_var.set(f"{best_streak}天")

    def _query_totals(self, range_start_ts: int, range_end_ts: int, now_ts: int) -> Dict[str, int]:
        cur = self.conn.cursor()
        rows = cur.execute(
            """
            SELECT
                subject,
                SUM(
                    max(
                        0,
                        min(coalesce(end_ts, ?), ?) - max(start_ts, ?)
                    )
                ) AS seconds
            FROM sessions
            WHERE start_ts < ? AND coalesce(end_ts, ?) > ?
            GROUP BY subject
            """,
            (now_ts, range_end_ts, range_start_ts, range_end_ts, now_ts, range_start_ts),
        ).fetchall()

        totals: Dict[str, int] = {}
        for row in rows:
            totals[str(row["subject"])] = int(row["seconds"] or 0)
        return totals

    def _get_checkin_days(self, now_ts: int):
        cur = self.conn.cursor()
        rows = cur.execute(
            "SELECT start_ts, coalesce(end_ts, ?) AS end_ts FROM sessions",
            (now_ts,),
        ).fetchall()

        days = set()
        for row in rows:
            start_ts = int(row["start_ts"])
            end_ts = int(row["end_ts"])
            if end_ts <= start_ts:
                continue

            start_dt = datetime.fromtimestamp(start_ts)
            end_dt = datetime.fromtimestamp(end_ts)

            d = datetime(start_dt.year, start_dt.month, start_dt.day)
            end_day = datetime(end_dt.year, end_dt.month, end_dt.day)

            while d <= end_day:
                day_start_ts = int(d.timestamp())
                day_end_ts = int((d + timedelta(days=1)).timestamp())
                overlap = min(end_ts, day_end_ts) - max(start_ts, day_start_ts)
                if overlap > 0:
                    days.add(d.date())
                d = d + timedelta(days=1)

        return days

    def _compute_checkin_streaks(self, now_ts: int) -> Tuple[bool, int, int]:
        checkin_days = self._get_checkin_days(now_ts)
        today = datetime.now().date()
        yesterday = today - timedelta(days=1)

        today_checked = today in checkin_days

        streak = 0
        if today_checked:
            d = today
        elif yesterday in checkin_days:
            d = yesterday
        else:
            d = None

        while d is not None and d in checkin_days:
            streak += 1
            d = d - timedelta(days=1)

        best = 0
        if checkin_days:
            sorted_days = sorted(checkin_days)
            best = 1
            run = 1
            prev = sorted_days[0]
            for day in sorted_days[1:]:
                if (day - prev).days == 1:
                    run += 1
                else:
                    run = 1
                if run > best:
                    best = run
                prev = day

        return today_checked, streak, best

    def _day_range(self, now: datetime) -> Tuple[int, int]:
        start = datetime(now.year, now.month, now.day)
        end = start + timedelta(days=1)
        return int(start.timestamp()), int(end.timestamp())

    def _week_range(self, now: datetime) -> Tuple[int, int]:
        start_day = datetime(now.year, now.month, now.day)
        start = start_day - timedelta(days=start_day.weekday())
        end = start + timedelta(days=7)
        return int(start.timestamp()), int(end.timestamp())

    def on_close(self) -> None:
        if self.current_session_id is not None:
            res = messagebox.askyesnocancel(
                "退出",
                "当前有正在计时的学习。\n\n是：结束计时并退出\n否：直接退出（下次再结束）\n取消：返回",
            )
            if res is None:
                return
            if res is True:
                self._stop_session_internal(int(time.time()))

        self.conn.commit()
        self.conn.close()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    StudyTimerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
