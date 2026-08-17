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

let trendChart = null;
let currentPage = 1;
const pageSize = 20;
let allData = [];

async function api(path, options = {}) {
    const resp = await fetch(path, {
        headers: { 'Content-Type': 'application/json' },
        ...options,
        body: options.body ? JSON.stringify(options.body) : undefined,
    });
    if (resp.status === 401) { window.location.href = '/auth/page'; return; }
    return resp.json();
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
        return d.toLocaleDateString('zh-CN');
    } catch { return isoStr; }
}

function buildParams() {
    const params = new URLSearchParams();
    const platform = document.getElementById('filter-platform').value;
    const keyword = document.getElementById('filter-keyword').value;
    const startDate = document.getElementById('filter-start-date').value;
    const endDate = document.getElementById('filter-end-date').value;
    if (platform) params.set('platform', platform);
    if (keyword) params.set('keyword', keyword);
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    return params;
}

async function refreshData() {
    const params = buildParams();
    const data = await api('/monitor/api/distillation?' + params.toString());
    if (!data || !data.success) return;

    document.getElementById('total-distillations').textContent = data.total_distillations || 0;
    document.getElementById('total-mentions').textContent = data.total_mentions || 0;
    document.getElementById('unique-keywords').textContent = data.unique_keywords || 0;
    document.getElementById('active-platforms').textContent = data.active_platforms || 0;

    // Populate keyword filter
    const keywordSelect = document.getElementById('filter-keyword');
    const currentKeyword = keywordSelect.value;
    keywordSelect.innerHTML = '<option value="">全部关键词</option>';
    (data.keywords || []).forEach(kw => {
        const opt = document.createElement('option');
        opt.value = kw;
        opt.textContent = kw;
        keywordSelect.appendChild(opt);
    });
    keywordSelect.value = currentKeyword;

    renderTrendChart(data.trend || []);
    allData = data.items || [];
    currentPage = 1;
    renderTable();
}

function renderTrendChart(trend) {
    const ctx = document.getElementById('distillationTrendChart');
    if (!ctx) return;
    const labels = trend.map(t => t.date);
    const data = trend.map(t => t.count);

    if (trendChart) {
        trendChart.data.labels = labels;
        trendChart.data.datasets[0].data = data;
        trendChart.update();
        return;
    }

    trendChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [{
                label: '蒸馏词数量',
                data,
                borderColor: '#3b82f6',
                backgroundColor: 'rgba(59,130,246,0.1)',
                fill: true,
                tension: 0.3,
            }],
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

function renderTable() {
    const tbody = document.getElementById('distillation-table');
    const start = (currentPage - 1) * pageSize;
    const pageData = allData.slice(start, start + pageSize);

    if (!pageData.length) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty-state">暂无数据</td></tr>';
        renderPagination(0);
        return;
    }

    tbody.innerHTML = pageData.map(r => `
        <tr>
            <td><strong>${escapeHtml(r.distillation_word)}</strong></td>
            <td>${escapeHtml(r.keyword)}</td>
            <td><span class="platform-badge ${r.platform}">${MONITOR_PLATFORMS[r.platform]?.icon || '🔹'} ${MONITOR_PLATFORMS[r.platform]?.name || r.platform}</span></td>
            <td>${r.mention_count}</td>
            <td>${formatTime(r.first_seen)}</td>
            <td>${formatTime(r.last_seen)}</td>
        </tr>
    `).join('');

    renderPagination(allData.length);
}

function renderPagination(total) {
    const container = document.getElementById('distillation-pagination');
    const totalPages = Math.ceil(total / pageSize);
    if (totalPages <= 1) { container.innerHTML = ''; return; }

    container.innerHTML = `
        <button onclick="goToPage(${currentPage - 1})" ${currentPage <= 1 ? 'disabled' : ''}>上一页</button>
        <span class="page-info">第 ${currentPage} / ${totalPages} 页（共 ${total} 条）</span>
        <button onclick="goToPage(${currentPage + 1})" ${currentPage >= totalPages ? 'disabled' : ''}>下一页</button>
    `;
}

function goToPage(page) {
    const totalPages = Math.ceil(allData.length / pageSize);
    if (page < 1 || page > totalPages) return;
    currentPage = page;
    renderTable();
}

function applyFilters() { refreshData(); }

function resetFilters() {
    document.getElementById('filter-platform').value = '';
    document.getElementById('filter-keyword').value = '';
    document.getElementById('filter-start-date').value = '';
    document.getElementById('filter-end-date').value = '';
    refreshData();
}

function exportData() {
    const params = buildParams();
    params.set('format', 'csv');
    window.location.href = '/monitor/api/export?' + params.toString();
}

// Init platform filter
(function initFilters() {
    const select = document.getElementById('filter-platform');
    Object.entries(MONITOR_PLATFORMS).forEach(([key, p]) => {
        const opt = document.createElement('option');
        opt.value = key;
        opt.textContent = p.icon + ' ' + p.name;
        select.appendChild(opt);
    });
})();

document.addEventListener('DOMContentLoaded', () => {
    refreshData();
    setInterval(refreshData, 300000);
});
