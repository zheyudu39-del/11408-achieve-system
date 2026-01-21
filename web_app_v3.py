import sqlite3
import time
import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from flask import Flask, jsonify, request, render_template_string, send_file
import io

app = Flask(__name__)

SUBJECTS = ["数学一", "英语一", "计算机组成原理", "操作系统", "计算机网络", "数据结构"]
DB_PATH = Path(__file__).with_name("study.db")

QUOTES = [
    "既然选择了远方，便只顾风雨兼程。",
    "努力不一定成功，但放弃一定失败。",
    "你现在的努力，是为了以后有更多选择。",
    "把每一天当作最后一天来学习。",
    "坚持下去，你会感谢现在的自己。",
    "考研不是终点，而是新的起点。",
    "天道酬勤，功不唐捐。",
    "今天的汗水，明天的收获。",
    "别人在努力的时候，你没有资格偷懒。",
    "熬过最苦的日子，做最闪耀的自己。",
]

ACHIEVEMENTS = [
    {"id": "first_hour", "name": "初出茅庐", "desc": "累计学习1小时", "condition": lambda s: s["total_hours"] >= 1},
    {"id": "ten_hours", "name": "小试牛刀", "desc": "累计学习10小时", "condition": lambda s: s["total_hours"] >= 10},
    {"id": "fifty_hours", "name": "渐入佳境", "desc": "累计学习50小时", "condition": lambda s: s["total_hours"] >= 50},
    {"id": "hundred_hours", "name": "百炼成钢", "desc": "累计学习100小时", "condition": lambda s: s["total_hours"] >= 100},
    {"id": "three_hundred", "name": "持之以恒", "desc": "累计学习300小时", "condition": lambda s: s["total_hours"] >= 300},
    {"id": "five_hundred", "name": "学霸初成", "desc": "累计学习500小时", "condition": lambda s: s["total_hours"] >= 500},
    {"id": "thousand", "name": "千锤百炼", "desc": "累计学习1000小时", "condition": lambda s: s["total_hours"] >= 1000},
    {"id": "streak_7", "name": "周周不断", "desc": "连续打卡7天", "condition": lambda s: s["streak"] >= 7},
    {"id": "streak_30", "name": "月月坚持", "desc": "连续打卡30天", "condition": lambda s: s["streak"] >= 30},
    {"id": "streak_100", "name": "百日冲刺", "desc": "连续打卡100天", "condition": lambda s: s["streak"] >= 100},
    {"id": "all_subjects", "name": "全面发展", "desc": "所有科目都学过", "condition": lambda s: s["subjects_count"] >= 6},
    {"id": "daily_4h", "name": "日进斗金", "desc": "单日学习超4小时", "condition": lambda s: s["max_daily"] >= 4},
    {"id": "daily_8h", "name": "废寝忘食", "desc": "单日学习超8小时", "condition": lambda s: s["max_daily"] >= 8},
]


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject TEXT NOT NULL,
        start_ts INTEGER NOT NULL,
        end_ts INTEGER,
        note TEXT DEFAULT ''
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS checkins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL UNIQUE,
        ts INTEGER NOT NULL
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS milestones (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        date TEXT NOT NULL,
        completed INTEGER DEFAULT 0
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS weakpoints (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        resolved INTEGER DEFAULT 0
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS subject_goals (
        subject TEXT PRIMARY KEY,
        weekly_minutes INTEGER DEFAULT 0
    )""")
    cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('daily_goal_minutes', '240')")
    cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('weekly_goal_minutes', '1500')")
    cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('exam_date', '2026-12-19')")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start_ts)")
    try:
        cur.execute("ALTER TABLE sessions ADD COLUMN note TEXT DEFAULT ''")
    except:
        pass
    conn.commit()
    conn.close()


def format_duration(seconds):
    seconds = max(0, int(seconds))
    h, m, s = seconds // 3600, (seconds % 3600) // 60, seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def get_setting(key, default=""):
    conn = get_db()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key, value):
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()


def day_range(dt):
    start = datetime(dt.year, dt.month, dt.day)
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())


def week_range(now):
    start = datetime(now.year, now.month, now.day) - timedelta(days=now.weekday())
    return int(start.timestamp()), int((start + timedelta(days=7)).timestamp())


def month_range(year, month):
    start = datetime(year, month, 1)
    if month == 12:
        end = datetime(year + 1, 1, 1)
    else:
        end = datetime(year, month + 1, 1)
    return int(start.timestamp()), int(end.timestamp())


def query_totals(start_ts, end_ts, now_ts):
    conn = get_db()
    rows = conn.execute("""
        SELECT subject, SUM(max(0, min(coalesce(end_ts, ?), ?) - max(start_ts, ?))) AS seconds
        FROM sessions WHERE start_ts < ? AND coalesce(end_ts, ?) > ?
        GROUP BY subject
    """, (now_ts, end_ts, start_ts, end_ts, now_ts, start_ts)).fetchall()
    conn.close()
    return {r["subject"]: int(r["seconds"] or 0) for r in rows}


def get_all_time_totals():
    now_ts = int(time.time())
    conn = get_db()
    rows = conn.execute("SELECT subject, SUM(max(0, coalesce(end_ts, ?) - start_ts)) AS seconds FROM sessions GROUP BY subject", (now_ts,)).fetchall()
    conn.close()
    return {r["subject"]: int(r["seconds"] or 0) for r in rows}


def get_checkin_days(now_ts):
    conn = get_db()
    rows = conn.execute("SELECT start_ts, coalesce(end_ts, ?) AS end_ts FROM sessions", (now_ts,)).fetchall()
    conn.close()
    days = set()
    for r in rows:
        s, e = int(r["start_ts"]), int(r["end_ts"])
        if e <= s: continue
        d = datetime.fromtimestamp(s).replace(hour=0, minute=0, second=0, microsecond=0)
        end_d = datetime.fromtimestamp(e).replace(hour=0, minute=0, second=0, microsecond=0)
        while d <= end_d:
            days.add(d.date())
            d += timedelta(days=1)
    return days


def compute_streaks(now_ts):
    days = get_checkin_days(now_ts)
    today, yesterday = datetime.now().date(), datetime.now().date() - timedelta(days=1)
    today_checked = today in days
    streak = 0
    d = today if today_checked else (yesterday if yesterday in days else None)
    while d and d in days:
        streak += 1
        d -= timedelta(days=1)
    best = 0
    if days:
        sorted_d = sorted(days)
        run = 1
        for i in range(1, len(sorted_d)):
            run = run + 1 if (sorted_d[i] - sorted_d[i-1]).days == 1 else 1
            best = max(best, run)
        best = max(best, 1)
    return today_checked, streak, best


def is_signed_today():
    conn = get_db()
    row = conn.execute("SELECT id FROM checkins WHERE date = ?", (datetime.now().strftime("%Y-%m-%d"),)).fetchone()
    conn.close()
    return row is not None


def do_checkin():
    conn = get_db()
    try:
        conn.execute("INSERT INTO checkins(date, ts) VALUES (?, ?)", (datetime.now().strftime("%Y-%m-%d"), int(time.time())))
        conn.commit()
        ok = True
    except:
        ok = False
    conn.close()
    return ok


def get_daily_trend(days=14):
    now_ts = int(time.time())
    today = datetime.now().date()
    result = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        dt = datetime(d.year, d.month, d.day)
        s, e = day_range(dt)
        conn = get_db()
        row = conn.execute("SELECT SUM(max(0, min(coalesce(end_ts, ?), ?) - max(start_ts, ?))) AS sec FROM sessions WHERE start_ts < ? AND coalesce(end_ts, ?) > ?",
                           (now_ts, e, s, e, now_ts, s)).fetchone()
        conn.close()
        result.append({"date": d.strftime("%m-%d"), "hours": round((row["sec"] or 0) / 3600, 2)})
    return result


def get_subject_dist():
    totals = get_all_time_totals()
    return [round(totals.get(s, 0) / 3600, 2) for s in SUBJECTS]


def get_achievements_status():
    now_ts = int(time.time())
    totals = get_all_time_totals()
    total_hours = sum(totals.values()) / 3600
    _, streak, best = compute_streaks(now_ts)
    subjects_count = sum(1 for s in SUBJECTS if totals.get(s, 0) > 0)
    
    conn = get_db()
    rows = conn.execute("SELECT date(start_ts, 'unixepoch', 'localtime') as d, SUM(coalesce(end_ts, ?) - start_ts) as sec FROM sessions GROUP BY d", (now_ts,)).fetchall()
    conn.close()
    max_daily = max((r["sec"] or 0) / 3600 for r in rows) if rows else 0
    
    stats = {"total_hours": total_hours, "streak": max(streak, best), "subjects_count": subjects_count, "max_daily": max_daily}
    earned = []
    for a in ACHIEVEMENTS:
        if a["condition"](stats):
            earned.append({"id": a["id"], "name": a["name"], "desc": a["desc"]})
    return earned, len(ACHIEVEMENTS)


def get_exam_countdown():
    exam_date = get_setting("exam_date", "2026-12-19")
    try:
        exam = datetime.strptime(exam_date, "%Y-%m-%d").date()
        delta = (exam - datetime.now().date()).days
        return max(0, delta), exam_date
    except:
        return 0, exam_date


def get_monthly_stats(year, month):
    now_ts = int(time.time())
    s, e = month_range(year, month)
    totals = query_totals(s, e, now_ts)
    daily = []
    d = datetime(year, month, 1)
    end_month = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    while d < end_month:
        ds, de = day_range(d)
        conn = get_db()
        row = conn.execute("SELECT SUM(max(0, min(coalesce(end_ts, ?), ?) - max(start_ts, ?))) AS sec FROM sessions WHERE start_ts < ? AND coalesce(end_ts, ?) > ?",
                           (now_ts, de, ds, de, now_ts, ds)).fetchone()
        conn.close()
        daily.append({"day": d.day, "hours": round((row["sec"] or 0) / 3600, 2)})
        d += timedelta(days=1)
    return {"totals": {s: round(totals.get(s, 0) / 3600, 2) for s in SUBJECTS}, "daily": daily, "total": round(sum(totals.values()) / 3600, 2)}


def get_subject_goals():
    conn = get_db()
    rows = conn.execute("SELECT subject, weekly_minutes FROM subject_goals").fetchall()
    conn.close()
    return {r["subject"]: r["weekly_minutes"] for r in rows}


def set_subject_goal(subject, minutes):
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO subject_goals(subject, weekly_minutes) VALUES (?, ?)", (subject, minutes))
    conn.commit()
    conn.close()


def get_week_by_subject():
    now_ts = int(time.time())
    s, e = week_range(datetime.now())
    return query_totals(s, e, now_ts)


from templates_v3 import HTML_TEMPLATE


@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE, subjects=SUBJECTS)


@app.route('/api/stats')
def api_stats():
    now_ts = int(time.time())
    now = datetime.now()
    s_day, e_day = day_range(now)
    s_week, e_week = week_range(now)
    today_totals = query_totals(s_day, e_day, now_ts)
    week_totals = query_totals(s_week, e_week, now_ts)
    all_time = get_all_time_totals()
    
    today = {s: format_duration(today_totals.get(s, 0)) for s in SUBJECTS}
    week = {s: format_duration(week_totals.get(s, 0)) for s in SUBJECTS}
    all_t = {s: format_duration(all_time.get(s, 0)) for s in SUBJECTS}
    
    daily_goal = int(get_setting("daily_goal_minutes", "240"))
    weekly_goal = int(get_setting("weekly_goal_minutes", "1500"))
    today_sec = sum(today_totals.values())
    week_sec = sum(week_totals.values())
    
    today_checked, streak, best = compute_streaks(now_ts)
    countdown, _ = get_exam_countdown()
    
    conn = get_db()
    rows = conn.execute("SELECT id, subject, start_ts, end_ts, note FROM sessions ORDER BY start_ts DESC LIMIT 100").fetchall()
    conn.close()
    records = [{"id": r["id"], "subject": r["subject"], "date": datetime.fromtimestamp(r["start_ts"]).strftime("%Y-%m-%d"), "duration": format_duration((r["end_ts"] or now_ts) - r["start_ts"]), "note": r["note"] or ""} for r in rows]
    
    return jsonify({
        "subjects": SUBJECTS, "today": today, "week": week, "all_time": all_t,
        "today_total": format_duration(today_sec), "week_total": format_duration(week_sec), "all_time_total": format_duration(sum(all_time.values())),
        "daily_goal": format_duration(daily_goal * 60), "today_progress": (today_sec * 100 / (daily_goal * 60)) if daily_goal > 0 else 0,
        "week_progress": (week_sec * 100 / (weekly_goal * 60)) if weekly_goal > 0 else 0,
        "goal_reached": today_sec >= daily_goal * 60 if daily_goal > 0 else False,
        "signed_in": is_signed_today(), "streak": streak, "best_streak": best,
        "trend": get_daily_trend(14), "subject_dist": get_subject_dist(),
        "countdown": countdown, "quote": random.choice(QUOTES), "records": records
    })


@app.route('/api/add_entry', methods=['POST'])
def api_add_entry():
    d = request.json
    subject, date_str, minutes, note = d.get("subject", SUBJECTS[0]), d.get("date"), int(d.get("minutes", 0)), d.get("note", "")
    if not date_str or minutes <= 0: return jsonify({"ok": False})
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    start_ts = int(dt.replace(hour=9).timestamp())
    conn = get_db()
    conn.execute("INSERT INTO sessions(subject, start_ts, end_ts, note) VALUES (?, ?, ?, ?)", (subject, start_ts, start_ts + minutes * 60, note))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/delete/<int:id>', methods=['DELETE'])
def api_delete(id):
    conn = get_db()
    conn.execute("DELETE FROM sessions WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/checkin', methods=['POST'])
def api_checkin():
    return jsonify({"ok": do_checkin()})


@app.route('/api/goals', methods=['GET', 'POST'])
def api_goals():
    if request.method == 'GET':
        return jsonify({"daily": int(get_setting("daily_goal_minutes", "240")), "weekly": int(get_setting("weekly_goal_minutes", "1500"))})
    d = request.json
    set_setting("daily_goal_minutes", d.get("daily", 240))
    set_setting("weekly_goal_minutes", d.get("weekly", 1500))
    return jsonify({"ok": True})


@app.route('/api/monthly')
def api_monthly():
    y, m = int(request.args.get("year", datetime.now().year)), int(request.args.get("month", datetime.now().month))
    return jsonify(get_monthly_stats(y, m))


@app.route('/api/subject_goals', methods=['GET', 'POST'])
def api_subject_goals():
    if request.method == 'GET':
        return jsonify(get_subject_goals())
    d = request.json
    set_subject_goal(d["subject"], d["minutes"])
    return jsonify({"ok": True})


@app.route('/api/week_by_subject')
def api_week_by_subject():
    return jsonify(get_week_by_subject())


@app.route('/api/milestones', methods=['GET', 'POST'])
def api_milestones():
    conn = get_db()
    if request.method == 'GET':
        rows = conn.execute("SELECT * FROM milestones ORDER BY date").fetchall()
        conn.close()
        return jsonify([{"id": r["id"], "title": r["title"], "date": r["date"], "completed": bool(r["completed"])} for r in rows])
    d = request.json
    conn.execute("INSERT INTO milestones(title, date) VALUES (?, ?)", (d["title"], d["date"]))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/milestones/<int:id>/complete', methods=['POST'])
def api_milestone_complete(id):
    conn = get_db()
    conn.execute("UPDATE milestones SET completed = 1 WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/milestones/<int:id>', methods=['DELETE'])
def api_milestone_delete(id):
    conn = get_db()
    conn.execute("DELETE FROM milestones WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/weakpoints', methods=['GET', 'POST'])
def api_weakpoints():
    conn = get_db()
    if request.method == 'GET':
        rows = conn.execute("SELECT * FROM weakpoints ORDER BY created_at DESC").fetchall()
        conn.close()
        return jsonify([{"id": r["id"], "subject": r["subject"], "content": r["content"], "resolved": bool(r["resolved"])} for r in rows])
    d = request.json
    conn.execute("INSERT INTO weakpoints(subject, content, created_at) VALUES (?, ?, ?)", (d["subject"], d["content"], int(time.time())))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/weakpoints/<int:id>/resolve', methods=['POST'])
def api_weakpoint_resolve(id):
    conn = get_db()
    conn.execute("UPDATE weakpoints SET resolved = 1 WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/weakpoints/<int:id>', methods=['DELETE'])
def api_weakpoint_delete(id):
    conn = get_db()
    conn.execute("DELETE FROM weakpoints WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/achievements')
def api_achievements():
    earned, total = get_achievements_status()
    return jsonify({"earned": earned, "total": total, "all": [{"id": a["id"], "name": a["name"], "desc": a["desc"]} for a in ACHIEVEMENTS]})


@app.route('/api/settings', methods=['GET', 'POST'])
def api_settings():
    if request.method == 'GET':
        return jsonify({"exam_date": get_setting("exam_date", "2026-12-19")})
    set_setting("exam_date", request.json.get("exam_date", "2026-12-19"))
    return jsonify({"ok": True})


@app.route('/api/export_csv')
def api_export_csv():
    y, m = int(request.args.get("year", datetime.now().year)), int(request.args.get("month", datetime.now().month))
    s, e = month_range(y, m)
    conn = get_db()
    rows = conn.execute("SELECT subject, start_ts, end_ts, note FROM sessions WHERE start_ts >= ? AND start_ts < ? ORDER BY start_ts", (s, e)).fetchall()
    conn.close()
    lines = ["科目,日期,开始时间,结束时间,时长(分钟),备注"]
    for r in rows:
        st, et = datetime.fromtimestamp(r["start_ts"]), datetime.fromtimestamp(r["end_ts"]) if r["end_ts"] else datetime.now()
        lines.append(f'{r["subject"]},{st.strftime("%Y-%m-%d")},{st.strftime("%H:%M")},{et.strftime("%H:%M")},{(r["end_ts"] or int(time.time())) - r["start_ts"]}//60,"{r["note"] or ""}"')
    output = io.BytesIO()
    output.write('\ufeff'.encode('utf-8') + '\n'.join(lines).encode('utf-8'))
    output.seek(0)
    return send_file(output, mimetype='text/csv', as_attachment=True, download_name=f'study_{y}_{m}.csv')


@app.route('/api/backup')
def api_backup():
    conn = get_db()
    data = {
        "sessions": [dict(r) for r in conn.execute("SELECT * FROM sessions").fetchall()],
        "settings": [dict(r) for r in conn.execute("SELECT * FROM settings").fetchall()],
        "checkins": [dict(r) for r in conn.execute("SELECT * FROM checkins").fetchall()],
        "milestones": [dict(r) for r in conn.execute("SELECT * FROM milestones").fetchall()],
        "weakpoints": [dict(r) for r in conn.execute("SELECT * FROM weakpoints").fetchall()],
        "subject_goals": [dict(r) for r in conn.execute("SELECT * FROM subject_goals").fetchall()]
    }
    conn.close()
    output = io.BytesIO()
    output.write(json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8'))
    output.seek(0)
    return send_file(output, mimetype='application/json', as_attachment=True, download_name=f'backup_{datetime.now().strftime("%Y%m%d")}.json')


@app.route('/api/restore', methods=['POST'])
def api_restore():
    data = request.json
    conn = get_db()
    for t in ["sessions", "settings", "checkins", "milestones", "weakpoints", "subject_goals"]:
        if t in data:
            for row in data[t]:
                cols = ", ".join(row.keys())
                vals = ", ".join(["?" for _ in row])
                try:
                    conn.execute(f"INSERT OR REPLACE INTO {t}({cols}) VALUES ({vals})", list(row.values()))
                except:
                    pass
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


if __name__ == '__main__':
    init_db()
    print("启动 11408 学习打卡系统 (完整版 v3)...")
    print("请在浏览器打开: http://127.0.0.1:5001")
    app.run(debug=False, port=5001)
