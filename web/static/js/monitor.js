const MONITOR_PLATFORMS = {
    deepseek: { name: 'DeepSeek', icon: '🤖' },
    doubao: { name: '豆包', icon: '🫧' },
    wenxin: { name: '文心一言', icon: '🔵' },
    qianwen: { name: '千问', icon: '🟣' },
    kimi: { name: 'Kimi', icon: '🌙' },
    xunfei: { name: '讯飞星火', icon: '🔥' },
    kua_ke: { name: '夸克AI', icon: '⚡' },
    baidu_ai: { name: '百度AI', icon: '🔴' },
    douyin_ai: { name: '抖音AI', icon: '🎵' },
    nami_ai: { name: '纳米AI', icon: '💎' },
    yuanbao: { name: '腾讯元宝', icon: '🟡' },
};

const qualityLabels = {
    direct: '直接推荐',
    reference: '参考引用',
    implicit: '间接提及'
};

const qualityClass = {
    direct: 'quality-direct',
    reference: 'quality-reference',
    implicit: 'quality-implicit'
};

let trendChart = null;
let sentimentTrendChart = null;
let platformDistChart = null;
let topRankDistChart = null;
let selectedPlatform = 'all';

async function api(path, options = {}) {
    const resp = await fetch(path, {
        headers: { 'Content-Type': 'application/json' },
        ...options,
        body: options.body ? JSON.stringify(options.body) : undefined,
    });
    if (resp.status === 401) {
        window.location.href = '/auth/page';
        return;
    }
    return resp.json();
}

// ========================
// Platform Selector
// ========================
function initPlatformSelector() {
    const container = document.getElementById('platform-selector');
    const allKeys = Object.keys(MONITOR_PLATFORMS);
    // "all" chip already in HTML, add the rest
    allKeys.forEach(key => {
        const p = MONITOR_PLATFORMS[key];
        const chip = document.createElement('div');
        chip.className = 'platform-chip';
        chip.dataset.platform = key;
        chip.innerHTML = `<span class="chip-icon">${p.icon}</span><span class="chip-text">${p.name}</span>`;
        chip.addEventListener('click', () => {
            document.querySelectorAll('.platform-chip').forEach(c => c.classList.remove('active'));
            chip.classList.add('active');
            selectedPlatform = key;
            refreshDashboard();
        });
        container.appendChild(chip);
    });
}

// ========================
// Dashboard
// ========================
async function refreshDashboard() {
    const params = new URLSearchParams();
    if (selectedPlatform !== 'all') params.set('platform', selectedPlatform);
    const qs = params.toString() ? '?' + params.toString() : '';

    const data = await api('/monitor/dashboard' + qs);
    if (!data || !data.success) return;

    const today = data.today || {};
    const overall = data.overall || {};

    document.getElementById('today-mentions').textContent = today.total_mentions || 0;
    document.getElementById('distillation-words').textContent = overall.distillation_word_count || 0;
    document.getElementById('phone-exposure').textContent = overall.phone_exposure || 0;
    document.getElementById('website-exposure').textContent = overall.website_exposure || 0;
    document.getElementById('positive-ratio').textContent = (overall.positive_ratio || 0) + '%';
    document.getElementById('top1-ratio').textContent = (overall.top1_ratio || 0) + '%';
    document.getElementById('top5-ratio').textContent = (overall.top5_ratio || 0) + '%';
    document.getElementById('top10-ratio').textContent = (overall.top10_ratio || 0) + '%';
    document.getElementById('top20-ratio').textContent = (overall.top20_ratio || 0) + '%';

    const changeEl = document.getElementById('mentions-change');
    const change = today.change_from_yesterday || 0;
    if (change > 0) {
        changeEl.textContent = `↑ +${change} 较昨日`;
        changeEl.className = 'stat-change up';
    } else if (change < 0) {
        changeEl.textContent = `↓ ${change} 较昨日`;
        changeEl.className = 'stat-change down';
    } else {
        changeEl.textContent = '';
    }

    renderPlatformDistribution(overall.platforms || []);
    renderPlatformDistChart(overall.platforms || []);
    renderTrend(data.trend || []);
    renderSentimentTrend(data.sentiment_trend || []);
    renderTopRankDist(data.top_rank_dist || {});
    renderResults(data.recent_results || []);

    await loadTasks();
}

// ========================
// Charts
// ========================
function renderPlatformDistribution(platforms) {
    const container = document.getElementById('platform-distribution');
    if (!container) return;
    if (!platforms.length) {
        container.innerHTML = '<div class="empty-state">暂无数据</div>';
        return;
    }
    const maxCount = Math.max(...platforms.map(p => p.count), 1);
    container.innerHTML = platforms.map(p => `
        <div class="platform-item">
            <span class="platform-name">${MONITOR_PLATFORMS[p.name]?.icon || '🔹'} ${MONITOR_PLATFORMS[p.name]?.name || p.name}</span>
            <span class="platform-count">${p.count}</span>
            <div class="platform-bar-bg">
                <div class="platform-bar-fill" style="width: ${(p.count / maxCount * 100).toFixed(1)}%"></div>
            </div>
        </div>
    `).join('');
}

function renderPlatformDistChart(platforms) {
    const ctx = document.getElementById('platformDistChart');
    if (!ctx) return;

    const labels = platforms.map(p => MONITOR_PLATFORMS[p.name]?.name || p.name);
    const data = platforms.map(p => p.count);
    const colors = ['#3b82f6','#f59e0b','#06b6d4','#8b5cf6','#10b981','#ef4444','#059669','#dc2626','#db2777','#00838f','#f9a825'];

    if (platformDistChart) {
        platformDistChart.data.labels = labels;
        platformDistChart.data.datasets[0].data = data;
        platformDistChart.update();
        return;
    }

    platformDistChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels,
            datasets: [{
                data,
                backgroundColor: colors.slice(0, labels.length),
                borderWidth: 2,
                borderColor: '#fff',
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'right', labels: { font: { size: 11 }, padding: 8 } },
            },
        },
    });
}

function renderTrend(trend) {
    const ctx = document.getElementById('trendChart');
    if (!ctx) return;

    const labels = trend.map(t => t.date);
    const foundData = trend.map(t => t.found);
    const totalData = trend.map(t => t.total);

    if (trendChart) {
        trendChart.data.labels = labels;
        trendChart.data.datasets[0].data = foundData;
        trendChart.data.datasets[1].data = totalData;
        trendChart.update();
        return;
    }

    trendChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                {
                    label: '已收录',
                    data: foundData,
                    borderColor: '#3b82f6',
                    backgroundColor: 'rgba(59,130,246,0.1)',
                    fill: true,
                    tension: 0.3,
                },
                {
                    label: '总检测',
                    data: totalData,
                    borderColor: '#9ca3af',
                    backgroundColor: 'rgba(156,163,175,0.1)',
                    fill: true,
                    tension: 0.3,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: { beginAtZero: true, ticks: { stepSize: 1 } },
                x: { ticks: { maxTicksLimit: 15 } },
            },
            plugins: { legend: { position: 'top' } },
        },
    });
}

function renderSentimentTrend(sentimentTrend) {
    const ctx = document.getElementById('sentimentTrendChart');
    if (!ctx) return;

    const labels = sentimentTrend.map(t => t.date);
    const positive = sentimentTrend.map(t => t.positive || 0);
    const neutral = sentimentTrend.map(t => t.neutral || 0);
    const negative = sentimentTrend.map(t => t.negative || 0);

    if (sentimentTrendChart) {
        sentimentTrendChart.data.labels = labels;
        sentimentTrendChart.data.datasets[0].data = positive;
        sentimentTrendChart.data.datasets[1].data = neutral;
        sentimentTrendChart.data.datasets[2].data = negative;
        sentimentTrendChart.update();
        return;
    }

    sentimentTrendChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                {
                    label: '正向',
                    data: positive,
                    borderColor: '#10b981',
                    backgroundColor: 'rgba(16,185,129,0.1)',
                    fill: true,
                    tension: 0.3,
                },
                {
                    label: '中性',
                    data: neutral,
                    borderColor: '#6b7280',
                    backgroundColor: 'rgba(107,114,128,0.1)',
                    fill: true,
                    tension: 0.3,
                },
                {
                    label: '负向',
                    data: negative,
                    borderColor: '#ef4444',
                    backgroundColor: 'rgba(239,68,68,0.1)',
                    fill: true,
                    tension: 0.3,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: { beginAtZero: true, ticks: { stepSize: 1 } },
                x: { ticks: { maxTicksLimit: 15 } },
            },
            plugins: { legend: { position: 'top' } },
        },
    });
}

function renderTopRankDist(topRankDist) {
    const ctx = document.getElementById('topRankDistChart');
    if (!ctx) return;

    const labels = ['TOP1', 'TOP2', 'TOP3', 'TOP4', 'TOP5', 'TOP10', 'TOP20'];
    const data = [
        topRankDist.top1 || 0,
        topRankDist.top2 || 0,
        topRankDist.top3 || 0,
        topRankDist.top4 || 0,
        topRankDist.top5 || 0,
        topRankDist.top10 || 0,
        topRankDist.top20 || 0,
    ];

    if (topRankDistChart) {
        topRankDistChart.data.datasets[0].data = data;
        topRankDistChart.update();
        return;
    }

    topRankDistChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: '收录次数',
                data,
                backgroundColor: ['#f59e0b','#f9a825','#fbbf24','#fcd34d','#fde68a','#e8d5b7','#d4c5a9'],
                borderRadius: 4,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: { beginAtZero: true, ticks: { stepSize: 1 } },
            },
            plugins: { legend: { display: false } },
        },
    });
}

// ========================
// Results Table
// ========================
function renderResults(results) {
    const tbody = document.getElementById('results-table');
    if (!results.length) {
        tbody.innerHTML = '<tr><td colspan="8" class="empty-state">暂无数据</td></tr>';
        return;
    }
    tbody.innerHTML = results.map(r => `
        <tr>
            <td>${escapeHtml(r.keyword)}</td>
            <td>${escapeHtml(r.brand)}</td>
            <td><span class="platform-badge ${r.platform}">${MONITOR_PLATFORMS[r.platform]?.icon || '🔹'} ${MONITOR_PLATFORMS[r.platform]?.name || r.platform}</span></td>
            <td><span class="${r.found ? 'status-found' : 'status-missing'}">${r.found ? '✓ 已收录' : '✗ 未收录'}</span></td>
            <td><span class="${qualityClass[r.citation_quality] || ''}">${qualityLabels[r.citation_quality] || r.citation_quality || '-'}</span></td>
            <td>${r.rank_position || '-'}</td>
            <td title="${escapeHtml(r.content_snippet || '')}">${escapeHtml((r.content_snippet || '').substring(0, 50))}</td>
            <td>${formatTime(r.search_time)}</td>
        </tr>
    `).join('');
}

// ========================
// Tasks
// ========================
async function loadTasks() {
    const data = await api('/monitor/tasks');
    if (!data || !data.success) return;

    const container = document.getElementById('task-list');
    const tasks = data.tasks || [];
    if (!tasks.length) {
        container.innerHTML = '<div class="empty-state">暂无监测任务，点击右上角创建</div>';
        return;
    }

    container.innerHTML = tasks.map(t => `
        <div class="task-item" id="task-${t.id}">
            <div class="task-info">
                <div class="task-name">${escapeHtml(t.name)}</div>
                <div class="task-meta">
                    <span>关键词: ${t.keywords.length}个</span>
                    <span>品牌: ${t.brands.join(', ')}</span>
                    <span>平台: ${(t.platforms || []).map(p => MONITOR_PLATFORMS[p]?.name || p).join(', ')}</span>
                    <span>频率: ${t.frequency}</span>
                    ${t.last_run_at ? `<span>上次运行: ${formatTime(t.last_run_at)}</span>` : ''}
                </div>
            </div>
            <div class="task-actions">
                <button class="btn btn-primary btn-sm" onclick="runTask('${t.id}')">立即执行</button>
                <button class="btn btn-danger btn-sm" onclick="deleteTask('${t.id}')">删除</button>
            </div>
        </div>
    `).join('');
}

function showCreateTaskModal() {
    document.getElementById('create-task-modal').style.display = 'flex';
    initTaskPlatformCheckboxes();
}

function closeCreateTaskModal() {
    document.getElementById('create-task-modal').style.display = 'none';
}

function initTaskPlatformCheckboxes() {
    const container = document.getElementById('task-platforms');
    if (container.dataset.filled) return;
    container.innerHTML = Object.entries(MONITOR_PLATFORMS).map(([key, p]) => `
        <label class="checkbox-label">
            <input type="checkbox" value="${key}" checked> ${p.icon} ${p.name}
        </label>
    `).join('');
    container.dataset.filled = '1';
}

async function createTask() {
    const name = document.getElementById('task-name').value.trim();
    if (!name) { alert('请输入任务名称'); return; }

    const keywords = document.getElementById('task-keywords').value.split('\n').map(s => s.trim()).filter(Boolean);
    const brands = document.getElementById('task-brands').value.split('\n').map(s => s.trim()).filter(Boolean);
    const platforms = [];
    document.querySelectorAll('#task-platforms input[type=checkbox]:checked').forEach(cb => platforms.push(cb.value));

    if (!keywords.length) { alert('请至少输入一个关键词'); return; }
    if (!brands.length) { alert('请至少输入一个品牌名'); return; }

    const body = {
        name,
        industry_id: document.getElementById('task-industry').value.trim(),
        keywords, brands, platforms,
        frequency: document.getElementById('task-frequency').value,
    };

    const data = await api('/monitor/tasks', { method: 'POST', body });
    if (data && data.success) {
        closeCreateTaskModal();
        document.getElementById('task-name').value = '';
        document.getElementById('task-keywords').value = '';
        document.getElementById('task-brands').value = '';
        await loadTasks();
    } else {
        alert('创建失败: ' + (data?.detail || '未知错误'));
    }
}

async function runTask(taskId) {
    const btn = document.querySelector(`#task-${taskId} .btn-primary`);
    const originalText = btn.textContent;
    btn.textContent = '执行中...';
    btn.disabled = true;

    try {
        const data = await api(`/monitor/tasks/${taskId}/run`, { method: 'POST' });
        if (data && data.success) {
            const body = document.getElementById('run-result-body');
            body.innerHTML = `
                <div class="run-result-summary">
                    <p>总检测: <strong>${data.total_checks}</strong> |
                    已收录: <strong style="color:#10b981">${data.found_count}</strong> |
                    失败: <strong style="color:#ef4444">${data.error_count}</strong></p>
                </div>
                ${data.errors && data.errors.length ? data.errors.map(e =>
                    `<div class="run-result-item error">${escapeHtml(e)}</div>`
                ).join('') : '<div class="run-result-item success">全部检测完成</div>'}
            `;
            document.getElementById('run-result-modal').style.display = 'flex';
            await refreshDashboard();
        } else {
            alert('执行失败: ' + (data?.detail || '未知错误'));
        }
    } catch (e) {
        alert('执行出错: ' + e.message);
    } finally {
        btn.textContent = originalText;
        btn.disabled = false;
    }
}

async function deleteTask(taskId) {
    if (!confirm('确定要删除此监测任务吗？')) return;
    const data = await api(`/monitor/tasks/${taskId}`, { method: 'DELETE' });
    if (data && data.success) await loadTasks();
}

// ========================
// Export
// ========================
function exportData() {
    document.getElementById('export-modal').style.display = 'flex';
}

async function doExport() {
    const format = document.querySelector('input[name="export-format"]:checked').value;
    const range = document.querySelector('input[name="export-range"]:checked').value;
    const params = new URLSearchParams({ format, range });
    if (selectedPlatform !== 'all') params.set('platform', selectedPlatform);

    const resp = await fetch('/monitor/api/export?' + params.toString());
    if (!resp.ok) { alert('导出失败'); return; }

    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `monitor_export_${new Date().toISOString().slice(0,10)}.${format}`;
    a.click();
    URL.revokeObjectURL(url);
    document.getElementById('export-modal').style.display = 'none';
}

// ========================
// Share
// ========================
function shareDashboard() {
    document.getElementById('share-modal').style.display = 'flex';
    generateShareLink();
}

async function generateShareLink() {
    const data = await api('/monitor/api/share', { method: 'POST', body: { platform: selectedPlatform } });
    if (data && data.success) {
        document.getElementById('share-link-input').value = data.share_url;
    }
}

function copyShareLink() {
    const input = document.getElementById('share-link-input');
    input.select();
    document.execCommand('copy');
    alert('链接已复制到剪贴板');
}

// ========================
// Utilities
// ========================
function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function formatTime(isoStr) {
    if (!isoStr) return '-';
    try {
        const d = new Date(isoStr);
        return d.toLocaleString('zh-CN', {
            month: '2-digit', day: '2-digit',
            hour: '2-digit', minute: '2-digit',
        });
    } catch {
        return isoStr;
    }
}

// ========================
// Init
// ========================
document.addEventListener('DOMContentLoaded', () => {
    initPlatformSelector();
    refreshDashboard();
    setInterval(refreshDashboard, 300000);
});
