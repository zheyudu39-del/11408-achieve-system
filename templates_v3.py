HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>11408 学习打卡</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); min-height: 100vh; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        h1 { color: white; text-align: center; margin-bottom: 10px; text-shadow: 2px 2px 4px rgba(0,0,0,0.2); }
        .countdown { text-align: center; color: #fff; font-size: 18px; margin-bottom: 5px; }
        .countdown span { font-size: 32px; font-weight: bold; color: #ffd700; }
        .quote { text-align: center; color: rgba(255,255,255,0.9); font-style: italic; margin-bottom: 20px; font-size: 14px; }
        .tabs { display: flex; gap: 10px; margin-bottom: 20px; flex-wrap: wrap; justify-content: center; }
        .tabs button { padding: 10px 20px; border: none; border-radius: 20px; cursor: pointer; background: rgba(255,255,255,0.2); color: white; font-size: 14px; transition: all 0.3s; }
        .tabs button:hover, .tabs button.active { background: white; color: #667eea; }
        .card { background: white; border-radius: 12px; padding: 20px; margin-bottom: 20px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); }
        .card h2 { color: #333; margin-bottom: 15px; font-size: 18px; border-bottom: 2px solid #667eea; padding-bottom: 8px; }
        .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }
        .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 20px; }
        .stat-item { display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid #eee; }
        .stat-item:last-child { border-bottom: none; }
        .stat-label { color: #666; }
        .stat-value { font-weight: 600; color: #333; }
        .stat-value.highlight { color: #667eea; }
        .stat-value.success { color: #27ae60; }
        .stat-value.warning { color: #e67e22; }
        select, button, input, textarea { padding: 10px; border-radius: 8px; border: 1px solid #ddd; font-size: 14px; }
        button { background: #667eea; color: white; border: none; cursor: pointer; transition: all 0.3s; }
        button:hover { background: #5a6fd6; }
        button.secondary { background: #95a5a6; }
        button.danger { background: #e74c3c; }
        button.success { background: #27ae60; }
        .form-row { display: flex; gap: 15px; flex-wrap: wrap; align-items: flex-end; margin-bottom: 15px; }
        .form-group { display: flex; flex-direction: column; flex: 1; min-width: 120px; }
        .form-group label { margin-bottom: 6px; color: #666; font-size: 14px; }
        .form-group input, .form-group select, .form-group textarea { width: 100%; }
        .chart-container { height: 280px; position: relative; }
        .progress-bar { height: 8px; background: #eee; border-radius: 4px; overflow: hidden; margin-top: 5px; }
        .progress-fill { height: 100%; background: linear-gradient(90deg, #667eea, #764ba2); transition: width 0.3s; }
        .records-table { width: 100%; border-collapse: collapse; }
        .records-table th, .records-table td { padding: 10px; text-align: left; border-bottom: 1px solid #eee; }
        .records-table th { background: #f8f9fa; }
        .badge { display: inline-block; padding: 8px 16px; margin: 5px; border-radius: 20px; font-size: 13px; }
        .badge.earned { background: linear-gradient(135deg, #ffd700, #ffb347); color: #333; }
        .badge.locked { background: #e0e0e0; color: #999; }
        .milestone-item, .weakpoint-item { padding: 12px; border: 1px solid #eee; border-radius: 8px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
        .milestone-item.completed { background: #d4edda; }
        .weakpoint-item.resolved { background: #d4edda; text-decoration: line-through; color: #666; }
        .hidden { display: none; }
        .modal { display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); justify-content: center; align-items: center; z-index: 1000; }
        .modal.active { display: flex; }
        .modal-content { background: white; padding: 24px; border-radius: 12px; width: 90%; max-width: 500px; max-height: 80vh; overflow-y: auto; }
    </style>
</head>
<body>
<div class="container">
    <h1>11408 学习打卡</h1>
    <div class="countdown">距离考研还有 <span id="countdownDays">0</span> 天</div>
    <div class="quote" id="dailyQuote"></div>
    
    <div class="tabs">
        <button class="active" onclick="showTab('home')">首页</button>
        <button onclick="showTab('report')">月度报表</button>
        <button onclick="showTab('plan')">学习计划</button>
        <button onclick="showTab('milestone')">里程碑</button>
        <button onclick="showTab('weakpoint')">薄弱点</button>
        <button onclick="showTab('achievement')">成就</button>
        <button onclick="showTab('settings')">设置</button>
    </div>

    <!-- HOME TAB -->
    <div id="tab-home">
        <div class="card">
            <h2>录入学习时间</h2>
            <div class="form-row">
                <div class="form-group"><label>科目</label><select id="entrySubject">{% for s in subjects %}<option value="{{ s }}">{{ s }}</option>{% endfor %}</select></div>
                <div class="form-group"><label>日期</label><input type="date" id="entryDate"></div>
                <div class="form-group" style="flex:0.5;"><label>时长(分钟)</label><input type="number" id="entryMinutes" min="1" placeholder="60"></div>
                <div class="form-group" style="flex:1;"><label>备注(可选)</label><input type="text" id="entryNote" placeholder="学了什么内容..."></div>
                <div class="form-group" style="flex:0.4;align-self:flex-end;"><button onclick="addEntry()">添加</button></div>
            </div>
            <div class="form-row">
                <button class="secondary" onclick="openGoalModal()">目标设置</button>
                <button id="checkinBtn" style="background:linear-gradient(135deg,#f093fb,#f5576c);" onclick="doCheckin()">签到</button>
            </div>
        </div>

        <div class="grid-3">
            <div class="card"><h2>今日统计</h2><div id="todayStats"></div><div class="stat-item"><span class="stat-label">合计</span><span id="todayTotal" class="stat-value highlight">00:00:00</span></div><div class="progress-bar"><div id="todayProgress" class="progress-fill" style="width:0%"></div></div></div>
            <div class="card"><h2>本周统计</h2><div id="weekStats"></div><div class="stat-item"><span class="stat-label">合计</span><span id="weekTotal" class="stat-value highlight">00:00:00</span></div><div class="progress-bar"><div id="weekProgress" class="progress-fill" style="width:0%"></div></div></div>
            <div class="card"><h2>目标 & 打卡</h2>
                <div class="stat-item"><span class="stat-label">每日目标</span><span id="dailyGoal" class="stat-value">04:00:00</span></div>
                <div class="stat-item"><span class="stat-label">今日达标</span><span id="goalStatus" class="stat-value warning">未达标</span></div>
                <div class="stat-item"><span class="stat-label">今日签到</span><span id="signedIn" class="stat-value">未签到</span></div>
                <div class="stat-item"><span class="stat-label">连续学习</span><span id="streak" class="stat-value highlight">0天</span></div>
                <div class="stat-item"><span class="stat-label">最长连续</span><span id="bestStreak" class="stat-value">0天</span></div>
            </div>
            <div class="card"><h2>累计学习时长</h2><div id="allTimeStats"></div><div class="stat-item"><span class="stat-label">总计</span><span id="allTimeTotal" class="stat-value highlight">00:00:00</span></div></div>
        </div>

        <div class="grid-2">
            <div class="card"><h2>每日学习趋势（近14天）</h2><div class="chart-container"><canvas id="trendChart"></canvas></div></div>
            <div class="card"><h2>科目学习分布</h2><div class="chart-container"><canvas id="radarChart"></canvas></div></div>
        </div>

        <div class="card"><h2>学习记录</h2><table class="records-table"><thead><tr><th>科目</th><th>日期</th><th>时长</th><th>备注</th><th>操作</th></tr></thead><tbody id="recordsBody"></tbody></table></div>
    </div>

    <!-- REPORT TAB -->
    <div id="tab-report" class="hidden">
        <div class="card">
            <h2>月度报表</h2>
            <div class="form-row">
                <div class="form-group" style="flex:0.3;"><label>年份</label><select id="reportYear"></select></div>
                <div class="form-group" style="flex:0.3;"><label>月份</label><select id="reportMonth"></select></div>
                <div class="form-group" style="flex:0.2;align-self:flex-end;"><button onclick="loadReport()">查询</button></div>
                <div class="form-group" style="flex:0.3;align-self:flex-end;"><button class="secondary" onclick="exportCSV()">导出CSV</button></div>
            </div>
        </div>
        <div class="grid-2">
            <div class="card"><h2>本月每日学习时长</h2><div class="chart-container"><canvas id="monthlyChart"></canvas></div></div>
            <div class="card"><h2>本月科目占比</h2><div class="chart-container"><canvas id="pieChart"></canvas></div></div>
        </div>
        <div class="card"><h2 id="monthSummaryTitle">月度汇总</h2><div id="monthSummary"></div></div>
    </div>

    <!-- PLAN TAB -->
    <div id="tab-plan" class="hidden">
        <div class="card">
            <h2>学习计划（每周目标）</h2>
            <p style="color:#666;margin-bottom:15px;">为每门科目设置每周学习目标（分钟），查看本周完成进度</p>
            <div id="planList"></div>
        </div>
    </div>

    <!-- MILESTONE TAB -->
    <div id="tab-milestone" class="hidden">
        <div class="card">
            <h2>里程碑</h2>
            <div class="form-row">
                <div class="form-group"><label>标题</label><input type="text" id="msTitle" placeholder="如：完成数学第一轮"></div>
                <div class="form-group" style="flex:0.4;"><label>日期</label><input type="date" id="msDate"></div>
                <div class="form-group" style="flex:0.3;align-self:flex-end;"><button onclick="addMilestone()">添加</button></div>
            </div>
            <div id="milestoneList" style="margin-top:20px;"></div>
        </div>
    </div>

    <!-- WEAKPOINT TAB -->
    <div id="tab-weakpoint" class="hidden">
        <div class="card">
            <h2>薄弱点 / 错题收集</h2>
            <div class="form-row">
                <div class="form-group" style="flex:0.3;"><label>科目</label><select id="wpSubject">{% for s in subjects %}<option value="{{ s }}">{{ s }}</option>{% endfor %}</select></div>
                <div class="form-group"><label>内容</label><textarea id="wpContent" rows="2" placeholder="记录薄弱知识点或错题..."></textarea></div>
                <div class="form-group" style="flex:0.2;align-self:flex-end;"><button onclick="addWeakpoint()">添加</button></div>
            </div>
            <div id="weakpointList" style="margin-top:20px;"></div>
        </div>
    </div>

    <!-- ACHIEVEMENT TAB -->
    <div id="tab-achievement" class="hidden">
        <div class="card">
            <h2>成就徽章</h2>
            <p style="color:#666;margin-bottom:15px;">完成特定目标解锁成就</p>
            <div id="achievementList"></div>
        </div>
    </div>

    <!-- SETTINGS TAB -->
    <div id="tab-settings" class="hidden">
        <div class="card">
            <h2>设置</h2>
            <div class="form-row">
                <div class="form-group"><label>考研日期</label><input type="date" id="examDate"></div>
                <div class="form-group" style="flex:0.3;align-self:flex-end;"><button onclick="saveExamDate()">保存</button></div>
            </div>
            <hr style="margin:20px 0;">
            <h3 style="margin-bottom:15px;">数据管理</h3>
            <div class="form-row">
                <button class="secondary" onclick="exportBackup()">导出备份(JSON)</button>
                <button class="secondary" onclick="document.getElementById('importFile').click()">导入备份</button>
                <input type="file" id="importFile" accept=".json" style="display:none;" onchange="importBackup(event)">
            </div>
        </div>
    </div>
</div>

<!-- Goal Modal -->
<div id="goalModal" class="modal">
    <div class="modal-content">
        <h3>目标设置</h3>
        <div class="form-group" style="margin-bottom:15px;"><label>每日目标（分钟）</label><input type="number" id="dailyGoalInput" min="0"></div>
        <div class="form-group" style="margin-bottom:15px;"><label>每周目标（分钟）</label><input type="number" id="weeklyGoalInput" min="0"></div>
        <div style="display:flex;gap:10px;justify-content:flex-end;"><button class="secondary" onclick="closeGoalModal()">取消</button><button onclick="saveGoal()">保存</button></div>
    </div>
</div>

<script>
const SUBJECTS = {{ subjects | tojson }};
let trendChart, radarChart, monthlyChart, pieChart;

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('entryDate').value = new Date().toISOString().slice(0,10);
    document.getElementById('msDate').value = new Date().toISOString().slice(0,10);
    const now = new Date();
    for(let y = now.getFullYear(); y >= 2024; y--) document.getElementById('reportYear').innerHTML += `<option value="${y}">${y}</option>`;
    for(let m = 1; m <= 12; m++) document.getElementById('reportMonth').innerHTML += `<option value="${m}" ${m===now.getMonth()+1?'selected':''}>${m}月</option>`;
    fetchData();
});

function showTab(name) {
    document.querySelectorAll('[id^="tab-"]').forEach(t => t.classList.add('hidden'));
    document.getElementById('tab-' + name).classList.remove('hidden');
    document.querySelectorAll('.tabs button').forEach((b,i) => b.classList.remove('active'));
    event.target.classList.add('active');
    if(name === 'report') loadReport();
    if(name === 'plan') loadPlan();
    if(name === 'milestone') loadMilestones();
    if(name === 'weakpoint') loadWeakpoints();
    if(name === 'achievement') loadAchievements();
    if(name === 'settings') loadSettings();
}

async function fetchData() {
    const res = await fetch('/api/stats');
    const data = await res.json();
    updateUI(data);
}

function fmt(sec) { const h=Math.floor(sec/3600),m=Math.floor((sec%3600)/60),s=sec%60; return `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`; }

function updateUI(data) {
    document.getElementById('countdownDays').textContent = data.countdown;
    document.getElementById('dailyQuote').textContent = `"${data.quote}"`;
    
    let html = '';
    SUBJECTS.forEach(s => html += `<div class="stat-item"><span class="stat-label">${s}</span><span class="stat-value">${data.today[s]||'00:00:00'}</span></div>`);
    document.getElementById('todayStats').innerHTML = html;
    document.getElementById('todayTotal').textContent = data.today_total;
    
    html = '';
    SUBJECTS.forEach(s => html += `<div class="stat-item"><span class="stat-label">${s}</span><span class="stat-value">${data.week[s]||'00:00:00'}</span></div>`);
    document.getElementById('weekStats').innerHTML = html;
    document.getElementById('weekTotal').textContent = data.week_total;
    
    html = '';
    SUBJECTS.forEach(s => html += `<div class="stat-item"><span class="stat-label">${s}</span><span class="stat-value">${data.all_time[s]||'00:00:00'}</span></div>`);
    document.getElementById('allTimeStats').innerHTML = html;
    document.getElementById('allTimeTotal').textContent = data.all_time_total;
    
    document.getElementById('dailyGoal').textContent = data.daily_goal;
    document.getElementById('todayProgress').style.width = Math.min(100, data.today_progress) + '%';
    document.getElementById('weekProgress').style.width = Math.min(100, data.week_progress) + '%';
    
    const gs = document.getElementById('goalStatus');
    gs.textContent = data.goal_reached ? '已达标' : '未达标';
    gs.className = 'stat-value ' + (data.goal_reached ? 'success' : 'warning');
    
    const si = document.getElementById('signedIn');
    si.textContent = data.signed_in ? '已签到' : '未签到';
    si.className = 'stat-value ' + (data.signed_in ? 'success' : 'warning');
    
    const cb = document.getElementById('checkinBtn');
    cb.textContent = data.signed_in ? '已签到 ✓' : '签到';
    cb.style.background = data.signed_in ? '#27ae60' : 'linear-gradient(135deg,#f093fb,#f5576c)';
    
    document.getElementById('streak').textContent = data.streak + '天';
    document.getElementById('bestStreak').textContent = data.best_streak + '天';
    
    let rhtml = '';
    data.records.forEach(r => rhtml += `<tr><td>${r.subject}</td><td>${r.date}</td><td>${r.duration}</td><td>${r.note||''}</td><td><button class="danger" style="padding:5px 10px;font-size:12px;" onclick="deleteRecord(${r.id})">删除</button></td></tr>`);
    document.getElementById('recordsBody').innerHTML = rhtml;
    
    updateCharts(data.trend, data.subject_dist);
}

function updateCharts(trend, dist) {
    if(trendChart) trendChart.destroy();
    trendChart = new Chart(document.getElementById('trendChart'), {
        type: 'line', data: { labels: trend.map(t=>t.date), datasets: [{ label: '小时', data: trend.map(t=>t.hours), borderColor: '#667eea', backgroundColor: 'rgba(102,126,234,0.1)', fill: true, tension: 0.4 }] },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } }
    });
    if(radarChart) radarChart.destroy();
    radarChart = new Chart(document.getElementById('radarChart'), {
        type: 'radar', data: { labels: SUBJECTS, datasets: [{ data: dist, backgroundColor: 'rgba(102,126,234,0.3)', borderColor: '#667eea', borderWidth: 2 }] },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { r: { beginAtZero: true } } }
    });
}

async function addEntry() {
    const subject = document.getElementById('entrySubject').value;
    const date = document.getElementById('entryDate').value;
    const minutes = parseInt(document.getElementById('entryMinutes').value) || 0;
    const note = document.getElementById('entryNote').value;
    if(!date) { alert('请选择日期'); return; }
    if(minutes <= 0) { alert('请输入有效时长'); return; }
    await fetch('/api/add_entry', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({subject, date, minutes, note}) });
    document.getElementById('entryMinutes').value = '';
    document.getElementById('entryNote').value = '';
    fetchData();
}

async function deleteRecord(id) { if(!confirm('确定删除？')) return; await fetch('/api/delete/'+id, {method:'DELETE'}); fetchData(); }
async function doCheckin() { const r = await fetch('/api/checkin', {method:'POST'}); const d = await r.json(); alert(d.ok ? '签到成功！' : '今天已签到'); fetchData(); }

function openGoalModal() { fetch('/api/goals').then(r=>r.json()).then(d=>{ document.getElementById('dailyGoalInput').value=d.daily; document.getElementById('weeklyGoalInput').value=d.weekly; document.getElementById('goalModal').classList.add('active'); }); }
function closeGoalModal() { document.getElementById('goalModal').classList.remove('active'); }
async function saveGoal() { await fetch('/api/goals', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({daily:parseInt(document.getElementById('dailyGoalInput').value)||0, weekly:parseInt(document.getElementById('weeklyGoalInput').value)||0})}); closeGoalModal(); fetchData(); }

async function loadReport() {
    const y = document.getElementById('reportYear').value, m = document.getElementById('reportMonth').value;
    const r = await fetch(`/api/monthly?year=${y}&month=${m}`);
    const d = await r.json();
    document.getElementById('monthSummaryTitle').textContent = `${y}年${m}月 汇总`;
    let html = `<div class="stat-item"><span class="stat-label">总学习时长</span><span class="stat-value highlight">${d.total} 小时</span></div>`;
    SUBJECTS.forEach(s => html += `<div class="stat-item"><span class="stat-label">${s}</span><span class="stat-value">${d.totals[s]||0} 小时</span></div>`);
    document.getElementById('monthSummary').innerHTML = html;
    
    if(monthlyChart) monthlyChart.destroy();
    monthlyChart = new Chart(document.getElementById('monthlyChart'), {
        type: 'bar', data: { labels: d.daily.map(x=>x.day+'日'), datasets: [{ label: '小时', data: d.daily.map(x=>x.hours), backgroundColor: '#667eea' }] },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }
    });
    if(pieChart) pieChart.destroy();
    const vals = SUBJECTS.map(s => d.totals[s]||0);
    pieChart = new Chart(document.getElementById('pieChart'), {
        type: 'doughnut', data: { labels: SUBJECTS, datasets: [{ data: vals, backgroundColor: ['#667eea','#764ba2','#f093fb','#f5576c','#4facfe','#00f2fe'] }] },
        options: { responsive: true, maintainAspectRatio: false }
    });
}

async function loadPlan() {
    const [goalsRes, weekRes] = await Promise.all([fetch('/api/subject_goals'), fetch('/api/week_by_subject')]);
    const goals = await goalsRes.json(), week = await weekRes.json();
    let html = '';
    SUBJECTS.forEach(s => {
        const goal = goals[s] || 0, actual = Math.round((week[s]||0)/60), pct = goal > 0 ? Math.min(100, actual*100/goal) : 0;
        html += `<div style="margin-bottom:20px;padding:15px;border:1px solid #eee;border-radius:8px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                <strong>${s}</strong>
                <div><input type="number" id="goal_${s}" value="${goal}" style="width:80px;"> 分钟/周 <button onclick="saveSubjectGoal('${s}')" style="margin-left:10px;padding:5px 10px;">保存</button></div>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:14px;color:#666;"><span>本周: ${actual} 分钟</span><span>${pct.toFixed(0)}%</span></div>
            <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>
        </div>`;
    });
    document.getElementById('planList').innerHTML = html;
}
async function saveSubjectGoal(s) { const m = parseInt(document.getElementById('goal_'+s).value)||0; await fetch('/api/subject_goals', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({subject:s, minutes:m})}); loadPlan(); }

async function loadMilestones() {
    const r = await fetch('/api/milestones'); const list = await r.json();
    let html = '';
    list.forEach(m => html += `<div class="milestone-item ${m.completed?'completed':''}"><div><strong>${m.title}</strong><br><small style="color:#666;">${m.date}</small></div><div>${m.completed?'<span style="color:#27ae60;">✓ 已完成</span>':'<button class="success" style="padding:5px 10px;" onclick="completeMilestone('+m.id+')">完成</button>'} <button class="danger" style="padding:5px 10px;margin-left:5px;" onclick="deleteMilestone(${m.id})">删除</button></div></div>`);
    document.getElementById('milestoneList').innerHTML = html || '<p style="color:#999;">暂无里程碑</p>';
}
async function addMilestone() { const t=document.getElementById('msTitle').value, d=document.getElementById('msDate').value; if(!t){alert('请输入标题');return;} await fetch('/api/milestones',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:t,date:d})}); document.getElementById('msTitle').value=''; loadMilestones(); }
async function completeMilestone(id) { await fetch('/api/milestones/'+id+'/complete',{method:'POST'}); loadMilestones(); }
async function deleteMilestone(id) { if(!confirm('确定删除？'))return; await fetch('/api/milestones/'+id,{method:'DELETE'}); loadMilestones(); }

async function loadWeakpoints() {
    const r = await fetch('/api/weakpoints'); const list = await r.json();
    let html = '';
    list.forEach(w => html += `<div class="weakpoint-item ${w.resolved?'resolved':''}"><div><strong>[${w.subject}]</strong> ${w.content}</div><div>${w.resolved?'':'<button class="success" style="padding:5px 10px;" onclick="resolveWeakpoint('+w.id+')">已解决</button>'} <button class="danger" style="padding:5px 10px;margin-left:5px;" onclick="deleteWeakpoint(${w.id})">删除</button></div></div>`);
    document.getElementById('weakpointList').innerHTML = html || '<p style="color:#999;">暂无薄弱点记录</p>';
}
async function addWeakpoint() { const s=document.getElementById('wpSubject').value, c=document.getElementById('wpContent').value; if(!c){alert('请输入内容');return;} await fetch('/api/weakpoints',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({subject:s,content:c})}); document.getElementById('wpContent').value=''; loadWeakpoints(); }
async function resolveWeakpoint(id) { await fetch('/api/weakpoints/'+id+'/resolve',{method:'POST'}); loadWeakpoints(); }
async function deleteWeakpoint(id) { if(!confirm('确定删除？'))return; await fetch('/api/weakpoints/'+id,{method:'DELETE'}); loadWeakpoints(); }

async function loadAchievements() {
    const r = await fetch('/api/achievements'); const d = await r.json();
    let html = `<p style="margin-bottom:15px;">已解锁 ${d.earned.length} / ${d.total} 个成就</p>`;
    d.earned.forEach(a => html += `<span class="badge earned">🏆 ${a.name} - ${a.desc}</span>`);
    d.all.filter(a => !d.earned.find(e=>e.id===a.id)).forEach(a => html += `<span class="badge locked">🔒 ${a.name} - ${a.desc}</span>`);
    document.getElementById('achievementList').innerHTML = html;
}

async function loadSettings() { const r = await fetch('/api/settings'); const d = await r.json(); document.getElementById('examDate').value = d.exam_date; }
async function saveExamDate() { await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({exam_date:document.getElementById('examDate').value})}); alert('保存成功'); fetchData(); }

async function exportCSV() {
    const y = document.getElementById('reportYear').value, m = document.getElementById('reportMonth').value;
    window.location.href = `/api/export_csv?year=${y}&month=${m}`;
}
async function exportBackup() { window.location.href = '/api/backup'; }
async function importBackup(e) {
    const file = e.target.files[0]; if(!file) return;
    const text = await file.text();
    await fetch('/api/restore', {method:'POST', headers:{'Content-Type':'application/json'}, body:text});
    alert('导入成功'); location.reload();
}
</script>
</body>
</html>
'''
