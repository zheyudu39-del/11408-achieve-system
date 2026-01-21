import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from flask import Flask, jsonify, request, render_template_string

app = Flask(__name__)

SUBJECTS = [
    "数学一",
    "英语一",
    "计算机组成原理",
    "操作系统",
    "计算机网络",
    "数据结构",
]

DB_PATH = Path(__file__).with_name("study.db")


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL,
            start_ts INTEGER NOT NULL,
            end_ts INTEGER
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS checkins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            ts INTEGER NOT NULL
        )
    """)
    cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('daily_goal_minutes', '240')")
    cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('weekly_goal_minutes', '1500')")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start_ts)")
    conn.commit()
    conn.close()


def format_duration(seconds):
    seconds = max(0, int(seconds))
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def get_setting_int(key, default):
    conn = get_db()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    if row is None:
        return default
    try:
        return int(row["value"])
    except (TypeError, ValueError):
        return default


def set_setting_int(key, value):
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (key, str(int(value))))
    conn.commit()
    conn.close()


def day_range(now):
    start = datetime(now.year, now.month, now.day)
    end = start + timedelta(days=1)
    return int(start.timestamp()), int(end.timestamp())


def week_range(now):
    start_day = datetime(now.year, now.month, now.day)
    start = start_day - timedelta(days=start_day.weekday())
    end = start + timedelta(days=7)
    return int(start.timestamp()), int(end.timestamp())


def query_totals(range_start_ts, range_end_ts, now_ts):
    conn = get_db()
    rows = conn.execute("""
        SELECT subject,
               SUM(max(0, min(coalesce(end_ts, ?), ?) - max(start_ts, ?))) AS seconds
        FROM sessions
        WHERE start_ts < ? AND coalesce(end_ts, ?) > ?
        GROUP BY subject
    """, (now_ts, range_end_ts, range_start_ts, range_end_ts, now_ts, range_start_ts)).fetchall()
    conn.close()
    return {row["subject"]: int(row["seconds"] or 0) for row in rows}


def get_checkin_days(now_ts):
    conn = get_db()
    rows = conn.execute("SELECT start_ts, coalesce(end_ts, ?) AS end_ts FROM sessions", (now_ts,)).fetchall()
    conn.close()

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


def compute_streaks(now_ts):
    checkin_days = get_checkin_days(now_ts)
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


HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>11408 学习打卡</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 1000px;
            margin: 0 auto;
        }
        h1 {
            color: white;
            text-align: center;
            margin-bottom: 20px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.2);
        }
        .card {
            background: white;
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 20px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }
        .card h2 {
            color: #333;
            margin-bottom: 15px;
            font-size: 18px;
            border-bottom: 2px solid #667eea;
            padding-bottom: 8px;
        }
        .timer-section {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            align-items: center;
        }
        select, button, input {
            padding: 10px 16px;
            border-radius: 8px;
            border: 1px solid #ddd;
            font-size: 14px;
        }
        select { min-width: 160px; }
        button {
            background: #667eea;
            color: white;
            border: none;
            cursor: pointer;
            transition: background 0.3s;
        }
        button:hover { background: #5a6fd6; }
        button.stop { background: #e74c3c; }
        button.stop:hover { background: #c0392b; }
        button.secondary { background: #95a5a6; }
        button.secondary:hover { background: #7f8c8d; }
        .current-status {
            margin-top: 15px;
            padding: 12px;
            background: #f8f9fa;
            border-radius: 8px;
            color: #333;
        }
        .current-status.active {
            background: #d4edda;
            color: #155724;
        }
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 20px;
        }
        .stat-item {
            display: flex;
            justify-content: space-between;
            padding: 8px 0;
            border-bottom: 1px solid #eee;
        }
        .stat-item:last-child { border-bottom: none; }
        .stat-label { color: #666; }
        .stat-value { font-weight: 600; color: #333; }
        .stat-value.highlight { color: #667eea; }
        .stat-value.success { color: #27ae60; }
        .stat-value.warning { color: #e67e22; }
        .records-table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 10px;
        }
        .records-table th, .records-table td {
            padding: 10px;
            text-align: left;
            border-bottom: 1px solid #eee;
        }
        .records-table th {
            background: #f8f9fa;
            font-weight: 600;
            color: #333;
        }
        .records-table tr:hover { background: #f8f9fa; }
        .delete-btn {
            background: #e74c3c;
            padding: 5px 10px;
            font-size: 12px;
        }
        .modal {
            display: none;
            position: fixed;
            top: 0; left: 0;
            width: 100%; height: 100%;
            background: rgba(0,0,0,0.5);
            justify-content: center;
            align-items: center;
            z-index: 1000;
        }
        .modal.active { display: flex; }
        .modal-content {
            background: white;
            padding: 24px;
            border-radius: 12px;
            width: 90%;
            max-width: 400px;
        }
        .modal-content h3 {
            margin-bottom: 20px;
            color: #333;
        }
        .form-group {
            margin-bottom: 15px;
        }
        .form-group label {
            display: block;
            margin-bottom: 5px;
            color: #666;
        }
        .form-group input, .form-group select {
            width: 100%;
        }
        .modal-buttons {
            display: flex;
            gap: 10px;
            justify-content: flex-end;
            margin-top: 20px;
        }
        .progress-bar {
            height: 8px;
            background: #eee;
            border-radius: 4px;
            overflow: hidden;
            margin-top: 5px;
        }
        .progress-bar-fill {
            height: 100%;
            background: linear-gradient(90deg, #667eea, #764ba2);
            transition: width 0.3s;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>11408 学习打卡</h1>

        <div class="card">
            <h2>计时</h2>
            <div class="timer-section">
                <select id="subject">
                    {% for s in subjects %}
                    <option value="{{ s }}">{{ s }}</option>
                    {% endfor %}
                </select>
                <button onclick="startSession()">开始</button>
                <button class="stop" onclick="stopSession()">结束</button>
                <button class="secondary" onclick="openManualModal()">手动补录</button>
                <button class="secondary" onclick="openGoalModal()">目标设置</button>
            </div>
            <div id="currentStatus" class="current-status">未开始计时</div>
        </div>

        <div class="stats-grid">
            <div class="card">
                <h2>今日统计</h2>
                <div id="todayStats"></div>
                <div class="stat-item" style="margin-top:10px;">
                    <span class="stat-label">合计</span>
                    <span id="todayTotal" class="stat-value highlight">00:00:00</span>
                </div>
                <div class="progress-bar"><div id="todayProgress" class="progress-bar-fill" style="width:0%"></div></div>
            </div>

            <div class="card">
                <h2>本周统计</h2>
                <div id="weekStats"></div>
                <div class="stat-item" style="margin-top:10px;">
                    <span class="stat-label">合计</span>
                    <span id="weekTotal" class="stat-value highlight">00:00:00</span>
                </div>
                <div class="progress-bar"><div id="weekProgress" class="progress-bar-fill" style="width:0%"></div></div>
            </div>

            <div class="card">
                <h2>目标 & 打卡</h2>
                <div class="stat-item">
                    <span class="stat-label">每日目标</span>
                    <span id="dailyGoal" class="stat-value">04:00:00</span>
                </div>
                <div class="stat-item">
                    <span class="stat-label">今日达标</span>
                    <span id="goalStatus" class="stat-value warning">未达标</span>
                </div>
                <div class="stat-item">
                    <span class="stat-label">今日打卡</span>
                    <span id="checkinStatus" class="stat-value">未打卡</span>
                </div>
                <div class="stat-item">
                    <span class="stat-label">连续打卡</span>
                    <span id="streak" class="stat-value highlight">0天</span>
                </div>
                <div class="stat-item">
                    <span class="stat-label">最长连续</span>
                    <span id="bestStreak" class="stat-value">0天</span>
                </div>
            </div>
        </div>

        <div class="card">
            <h2>学习记录</h2>
            <table class="records-table">
                <thead>
                    <tr><th>科目</th><th>开始</th><th>结束</th><th>时长</th><th>操作</th></tr>
                </thead>
                <tbody id="recordsBody"></tbody>
            </table>
        </div>
    </div>

    <div id="manualModal" class="modal">
        <div class="modal-content">
            <h3>手动补录</h3>
            <div class="form-group">
                <label>科目</label>
                <select id="manualSubject">
                    {% for s in subjects %}
                    <option value="{{ s }}">{{ s }}</option>
                    {% endfor %}
                </select>
            </div>
            <div class="form-group">
                <label>开始时间</label>
                <input type="datetime-local" id="manualStart">
            </div>
            <div class="form-group">
                <label>结束时间</label>
                <input type="datetime-local" id="manualEnd">
            </div>
            <div class="modal-buttons">
                <button class="secondary" onclick="closeManualModal()">取消</button>
                <button onclick="saveManual()">保存</button>
            </div>
        </div>
    </div>

    <div id="goalModal" class="modal">
        <div class="modal-content">
            <h3>目标设置</h3>
            <div class="form-group">
                <label>每日目标（分钟）</label>
                <input type="number" id="dailyGoalInput" min="0">
            </div>
            <div class="form-group">
                <label>每周目标（分钟）</label>
                <input type="number" id="weeklyGoalInput" min="0">
            </div>
            <div class="modal-buttons">
                <button class="secondary" onclick="closeGoalModal()">取消</button>
                <button onclick="saveGoal()">保存</button>
            </div>
        </div>
    </div>

    <script>
        let currentSession = null;
        let timerInterval = null;

        async function fetchData() {
            const res = await fetch('/api/stats');
            const data = await res.json();
            updateUI(data);
        }

        function updateUI(data) {
            currentSession = data.current_session;

            // Today stats
            let todayHtml = '';
            data.subjects.forEach(s => {
                todayHtml += `<div class="stat-item"><span class="stat-label">${s}</span><span class="stat-value">${data.today[s] || '00:00:00'}</span></div>`;
            });
            document.getElementById('todayStats').innerHTML = todayHtml;
            document.getElementById('todayTotal').textContent = data.today_total;

            // Week stats
            let weekHtml = '';
            data.subjects.forEach(s => {
                weekHtml += `<div class="stat-item"><span class="stat-label">${s}</span><span class="stat-value">${data.week[s] || '00:00:00'}</span></div>`;
            });
            document.getElementById('weekStats').innerHTML = weekHtml;
            document.getElementById('weekTotal').textContent = data.week_total;

            // Goals
            document.getElementById('dailyGoal').textContent = data.daily_goal;
            document.getElementById('todayProgress').style.width = Math.min(100, data.today_progress) + '%';
            document.getElementById('weekProgress').style.width = Math.min(100, data.week_progress) + '%';

            const goalStatus = document.getElementById('goalStatus');
            goalStatus.textContent = data.goal_reached ? '已达标' : '未达标';
            goalStatus.className = 'stat-value ' + (data.goal_reached ? 'success' : 'warning');

            const checkinStatus = document.getElementById('checkinStatus');
            checkinStatus.textContent = data.today_checked ? '已打卡' : '未打卡';
            checkinStatus.className = 'stat-value ' + (data.today_checked ? 'success' : 'warning');

            document.getElementById('streak').textContent = data.streak + '天';
            document.getElementById('bestStreak').textContent = data.best_streak + '天';

            // Records
            let recordsHtml = '';
            data.records.forEach(r => {
                recordsHtml += `<tr>
                    <td>${r.subject}</td>
                    <td>${r.start}</td>
                    <td>${r.end || '<span style="color:#e67e22">进行中</span>'}</td>
                    <td>${r.duration}</td>
                    <td><button class="delete-btn" onclick="deleteRecord(${r.id})">删除</button></td>
                </tr>`;
            });
            document.getElementById('recordsBody').innerHTML = recordsHtml;

            updateCurrentStatus();
        }

        function updateCurrentStatus() {
            const el = document.getElementById('currentStatus');
            if (currentSession) {
                const elapsed = Math.floor(Date.now() / 1000) - currentSession.start_ts;
                const h = Math.floor(elapsed / 3600);
                const m = Math.floor((elapsed % 3600) / 60);
                const s = elapsed % 60;
                const dur = `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
                el.textContent = `进行中：${currentSession.subject} | 已学习 ${dur}`;
                el.className = 'current-status active';
            } else {
                el.textContent = '未开始计时';
                el.className = 'current-status';
            }
        }

        async function startSession() {
            const subject = document.getElementById('subject').value;
            await fetch('/api/start', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({subject})
            });
            fetchData();
        }

        async function stopSession() {
            await fetch('/api/stop', {method: 'POST'});
            fetchData();
        }

        async function deleteRecord(id) {
            if (!confirm('确定删除这条记录吗？')) return;
            await fetch('/api/delete/' + id, {method: 'DELETE'});
            fetchData();
        }

        function openManualModal() {
            const now = new Date();
            const start = new Date(now - 3600000);
            document.getElementById('manualStart').value = start.toISOString().slice(0,16);
            document.getElementById('manualEnd').value = now.toISOString().slice(0,16);
            document.getElementById('manualModal').classList.add('active');
        }

        function closeManualModal() {
            document.getElementById('manualModal').classList.remove('active');
        }

        async function saveManual() {
            const subject = document.getElementById('manualSubject').value;
            const start = document.getElementById('manualStart').value;
            const end = document.getElementById('manualEnd').value;
            if (!start || !end) { alert('请填写时间'); return; }
            await fetch('/api/manual', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({subject, start, end})
            });
            closeManualModal();
            fetchData();
        }

        function openGoalModal() {
            fetch('/api/goals').then(r => r.json()).then(data => {
                document.getElementById('dailyGoalInput').value = data.daily;
                document.getElementById('weeklyGoalInput').value = data.weekly;
                document.getElementById('goalModal').classList.add('active');
            });
        }

        function closeGoalModal() {
            document.getElementById('goalModal').classList.remove('active');
        }

        async function saveGoal() {
            const daily = parseInt(document.getElementById('dailyGoalInput').value) || 0;
            const weekly = parseInt(document.getElementById('weeklyGoalInput').value) || 0;
            await fetch('/api/goals', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({daily, weekly})
            });
            closeGoalModal();
            fetchData();
        }

        fetchData();
        setInterval(() => {
            updateCurrentStatus();
        }, 1000);
        setInterval(fetchData, 30000);
    </script>
</body>
</html>
'''


@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE, subjects=SUBJECTS)


@app.route('/api/stats')
def api_stats():
    now_ts = int(time.time())
    now = datetime.now()
    conn = get_db()

    # Current session
    row = conn.execute("SELECT id, subject, start_ts FROM sessions WHERE end_ts IS NULL ORDER BY start_ts DESC LIMIT 1").fetchone()
    current_session = None
    if row:
        current_session = {"id": row["id"], "subject": row["subject"], "start_ts": row["start_ts"]}

    # Stats
    start_day, end_day = day_range(now)
    start_week, end_week = week_range(now)
    today_totals = query_totals(start_day, end_day, now_ts)
    week_totals = query_totals(start_week, end_week, now_ts)

    today = {s: format_duration(today_totals.get(s, 0)) for s in SUBJECTS}
    week = {s: format_duration(week_totals.get(s, 0)) for s in SUBJECTS}
    today_total_sec = sum(today_totals.values())
    week_total_sec = sum(week_totals.values())

    # Goals
    daily_goal = get_setting_int("daily_goal_minutes", 240)
    weekly_goal = get_setting_int("weekly_goal_minutes", 1500)
    daily_goal_sec = daily_goal * 60
    weekly_goal_sec = weekly_goal * 60

    today_progress = (today_total_sec * 100 / daily_goal_sec) if daily_goal_sec > 0 else 0
    week_progress = (week_total_sec * 100 / weekly_goal_sec) if weekly_goal_sec > 0 else 0
    goal_reached = today_total_sec >= daily_goal_sec if daily_goal_sec > 0 else False

    # Streaks
    today_checked, streak, best_streak = compute_streaks(now_ts)

    # Records
    rows = conn.execute("SELECT id, subject, start_ts, end_ts FROM sessions ORDER BY start_ts DESC LIMIT 100").fetchall()
    records = []
    for r in rows:
        start_ts = r["start_ts"]
        end_ts = r["end_ts"]
        duration = (end_ts if end_ts else now_ts) - start_ts
        records.append({
            "id": r["id"],
            "subject": r["subject"],
            "start": datetime.fromtimestamp(start_ts).strftime("%Y-%m-%d %H:%M"),
            "end": datetime.fromtimestamp(end_ts).strftime("%Y-%m-%d %H:%M") if end_ts else None,
            "duration": format_duration(duration)
        })
    conn.close()

    return jsonify({
        "subjects": SUBJECTS,
        "current_session": current_session,
        "today": today,
        "week": week,
        "today_total": format_duration(today_total_sec),
        "week_total": format_duration(week_total_sec),
        "daily_goal": format_duration(daily_goal_sec) if daily_goal_sec > 0 else "未设置",
        "today_progress": today_progress,
        "week_progress": week_progress,
        "goal_reached": goal_reached,
        "today_checked": today_checked,
        "streak": streak,
        "best_streak": best_streak,
        "records": records
    })


@app.route('/api/start', methods=['POST'])
def api_start():
    data = request.json
    subject = data.get("subject", SUBJECTS[0])
    now_ts = int(time.time())
    conn = get_db()
    conn.execute("UPDATE sessions SET end_ts = ? WHERE end_ts IS NULL", (now_ts,))
    conn.execute("INSERT INTO sessions(subject, start_ts, end_ts) VALUES (?, ?, NULL)", (subject, now_ts))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/stop', methods=['POST'])
def api_stop():
    now_ts = int(time.time())
    conn = get_db()
    conn.execute("UPDATE sessions SET end_ts = ? WHERE end_ts IS NULL", (now_ts,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route('/api/manual', methods=['POST'])
def api_manual():
    data = request.json
    subject = data.get("subject", SUBJECTS[0])
    start = data.get("start")
    end = data.get("end")
    start_ts = int(datetime.fromisoformat(start).timestamp())
    end_ts = int(datetime.fromisoformat(end).timestamp())
    if end_ts > start_ts:
        conn = get_db()
        conn.execute("INSERT INTO sessions(subject, start_ts, end_ts) VALUES (?, ?, ?)", (subject, start_ts, end_ts))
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


@app.route('/api/goals', methods=['GET', 'POST'])
def api_goals():
    if request.method == 'GET':
        return jsonify({
            "daily": get_setting_int("daily_goal_minutes", 240),
            "weekly": get_setting_int("weekly_goal_minutes", 1500)
        })
    else:
        data = request.json
        set_setting_int("daily_goal_minutes", data.get("daily", 240))
        set_setting_int("weekly_goal_minutes", data.get("weekly", 1500))
        return jsonify({"ok": True})


if __name__ == '__main__':
    init_db()
    print("启动 Web 版 11408 学习打卡系统...")
    print("请在浏览器打开: http://127.0.0.1:5000")
    app.run(debug=False, port=5000)
