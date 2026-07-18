const platformNames = {
    deepseek: 'DeepSeek',
    doubao: '豆包',
    wenxin: '文心一言',
    kimi: 'Kimi',
    xinghuo: '讯飞星火'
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

async function refreshDashboard() {
    const data = await api('/monitor/dashboard');
    if (!data || !data.success) return;

    const today = data.today || {};
    const overall = data.overall || {};

    document.getElementById('today-mentions').textContent = today.total_mentions || 0;
    document.getElementById('found-keywords').textContent = today.found_keywords || 0;
    document.getElementById('platforms-active').textContent = today.platforms_active || 0;
    document.getElementById('total-keywords').textContent = overall.total_keywords || 0;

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
    renderTrend(data.trend || []);
    renderResults(data.recent_results || []);

    await loadTasks();
    await loadAlerts();
}

function renderPlatformDistribution(platforms) {
    const container = document.getElementById('platform-distribution');
    if (!platforms.length) {
        container.innerHTML = '<div class="empty-state">暂无数据</div>';
        return;
    }
    const maxCount = Math.max(...platforms.map(p => p.count), 1);
    container.innerHTML = platforms.map(p => `
        <div class="platform-item">
            <span class="platform-name">${platformNames[p.name] || p.name}</span>
            <span class="platform-count">${p.count}</span>
            <div class="platform-bar-bg">
                <div class="platform-bar-fill" style="width: ${(p.count / maxCount * 100).toFixed(1)}%"></div>
            </div>
        </div>
    `).join('');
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
            plugins: {
                legend: { position: 'top' },
            },
        },
    });
}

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
            <td><span class="platform-badge ${r.platform}">${platformNames[r.platform] || r.platform}</span></td>
            <td><span class="${r.found ? 'status-found' : 'status-missing'}">${r.found ? '✓ 已收录' : '✗ 未收录'}</span></td>
            <td><span class="${qualityClass[r.citation_quality] || ''}">${qualityLabels[r.citation_quality] || r.citation_quality || '-'}</span></td>
            <td>${r.rank_position || '-'}</td>
            <td title="${escapeHtml(r.content_snippet || '')}">${escapeHtml((r.content_snippet || '').substring(0, 50))}</td>
            <td>${formatTime(r.search_time)}</td>
        </tr>
    `).join('');
}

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
                    <span>平台: ${(t.platforms || []).map(p => platformNames[p] || p).join(', ')}</span>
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

async function loadAlerts() {
    const data = await api('/monitor/alerts');
    if (!data || !data.success) return;

    const alerts = data.alerts || [];
    const unreadCount = alerts.filter(a => !a.is_read).length;
    document.getElementById('alert-count').textContent = unreadCount;

    const container = document.getElementById('alert-list');
    if (!alerts.length) {
        container.innerHTML = '<div class="empty-state">暂无告警</div>';
        return;
    }

    container.innerHTML = alerts.slice(0, 10).map(a => `
        <div class="alert-item" style="${a.is_read ? 'opacity:0.5' : ''}">
            <div>${escapeHtml(a.message)}</div>
            <div class="alert-time">${formatTime(a.created_at)}</div>
        </div>
    `).join('');
}

function showCreateTaskModal() {
    document.getElementById('create-task-modal').style.display = 'flex';
}

function closeCreateTaskModal() {
    document.getElementById('create-task-modal').style.display = 'none';
}

async function createTask() {
    const name = document.getElementById('task-name').value.trim();
    if (!name) {
        alert('请输入任务名称');
        return;
    }

    const keywords = document.getElementById('task-keywords').value
        .split('\n').map(s => s.trim()).filter(Boolean);
    const brands = document.getElementById('task-brands').value
        .split('\n').map(s => s.trim()).filter(Boolean);
    const platforms = [];
    document.querySelectorAll('.checkbox-group input[type=checkbox]:checked').forEach(cb => {
        platforms.push(cb.value);
    });

    if (!keywords.length) {
        alert('请至少输入一个关键词');
        return;
    }
    if (!brands.length) {
        alert('请至少输入一个品牌名');
        return;
    }

    const body = {
        name,
        industry_id: document.getElementById('task-industry').value.trim(),
        keywords,
        brands,
        platforms,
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
    if (data && data.success) {
        await loadTasks();
    }
}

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
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit',
        });
    } catch {
        return isoStr;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    refreshDashboard();
    setInterval(refreshDashboard, 300000);
});
