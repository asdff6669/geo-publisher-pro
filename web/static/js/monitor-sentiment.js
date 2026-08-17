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

const SENTIMENT_LABELS = { positive: '正向', neutral: '中性', negative: '负向' };
const SENTIMENT_COLORS = { positive: '#10b981', neutral: '#6b7280', negative: '#ef4444' };

let pieChart = null;
let trendChart = null;
let platformChart = null;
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
        return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
    } catch { return isoStr; }
}

function buildParams() {
    const params = new URLSearchParams();
    const platform = document.getElementById('filter-platform').value;
    const sentiment = document.getElementById('filter-sentiment').value;
    const startDate = document.getElementById('filter-start-date').value;
    const endDate = document.getElementById('filter-end-date').value;
    if (platform) params.set('platform', platform);
    if (sentiment) params.set('sentiment', sentiment);
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    return params;
}

async function refreshData() {
    const params = buildParams();
    const data = await api('/monitor/api/sentiment?' + params.toString());
    if (!data || !data.success) return;

    document.getElementById('positive-count').textContent = data.positive_count || 0;
    document.getElementById('neutral-count').textContent = data.neutral_count || 0;
    document.getElementById('negative-count').textContent = data.negative_count || 0;
    document.getElementById('positive-ratio').textContent = (data.positive_ratio || 0) + '%';

    renderPieChart(data);
    renderTrendChart(data.trend || []);
    renderPlatformChart(data.platform_comparison || []);
    allData = data.items || [];
    currentPage = 1;
    renderTable();
}

function renderPieChart(data) {
    const ctx = document.getElementById('sentimentPieChart');
    if (!ctx) return;
    const chartData = [data.positive_count || 0, data.neutral_count || 0, data.negative_count || 0];

    if (pieChart) {
        pieChart.data.datasets[0].data = chartData;
        pieChart.update();
        return;
    }

    pieChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['正向', '中性', '负向'],
            datasets: [{
                data: chartData,
                backgroundColor: ['#10b981', '#6b7280', '#ef4444'],
                borderWidth: 2,
                borderColor: '#fff',
            }],
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            plugins: {
                legend: { position: 'right' },
            },
        },
    });
}

function renderTrendChart(trend) {
    const ctx = document.getElementById('sentimentTrendChart');
    if (!ctx) return;
    const labels = trend.map(t => t.date);
    const positive = trend.map(t => t.positive || 0);
    const neutral = trend.map(t => t.neutral || 0);
    const negative = trend.map(t => t.negative || 0);

    if (trendChart) {
        trendChart.data.labels = labels;
        trendChart.data.datasets[0].data = positive;
        trendChart.data.datasets[1].data = neutral;
        trendChart.data.datasets[2].data = negative;
        trendChart.update();
        return;
    }

    trendChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                { label: '正向', data: positive, borderColor: '#10b981', backgroundColor: 'rgba(16,185,129,0.1)', fill: true, tension: 0.3 },
                { label: '中性', data: neutral, borderColor: '#6b7280', backgroundColor: 'rgba(107,114,128,0.1)', fill: true, tension: 0.3 },
                { label: '负向', data: negative, borderColor: '#ef4444', backgroundColor: 'rgba(239,68,68,0.1)', fill: true, tension: 0.3 },
            ],
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } }, x: { ticks: { maxTicksLimit: 15 } } },
            plugins: { legend: { position: 'top' } },
        },
    });
}

function renderPlatformChart(platformData) {
    const ctx = document.getElementById('platformSentimentChart');
    if (!ctx) return;
    const labels = platformData.map(p => MONITOR_PLATFORMS[p.platform]?.name || p.platform);
    const positive = platformData.map(p => p.positive || 0);
    const neutral = platformData.map(p => p.neutral || 0);
    const negative = platformData.map(p => p.negative || 0);

    if (platformChart) {
        platformChart.data.labels = labels;
        platformChart.data.datasets[0].data = positive;
        platformChart.data.datasets[1].data = neutral;
        platformChart.data.datasets[2].data = negative;
        platformChart.update();
        return;
    }

    platformChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [
                { label: '正向', data: positive, backgroundColor: '#10b981', borderRadius: 4 },
                { label: '中性', data: neutral, backgroundColor: '#6b7280', borderRadius: 4 },
                { label: '负向', data: negative, backgroundColor: '#ef4444', borderRadius: 4 },
            ],
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } },
            plugins: { legend: { position: 'top' } },
        },
    });
}

function renderTable() {
    const tbody = document.getElementById('sentiment-table');
    const start = (currentPage - 1) * pageSize;
    const pageData = allData.slice(start, start + pageSize);

    if (!pageData.length) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty-state">暂无数据</td></tr>';
        renderPagination(0);
        return;
    }

    tbody.innerHTML = pageData.map(r => `
        <tr>
            <td>${escapeHtml(r.keyword)}</td>
            <td>${escapeHtml(r.brand)}</td>
            <td><span class="platform-badge ${r.platform}">${MONITOR_PLATFORMS[r.platform]?.icon || '🔹'} ${MONITOR_PLATFORMS[r.platform]?.name || r.platform}</span></td>
            <td><span style="color:${SENTIMENT_COLORS[r.sentiment] || '#6b7280'};font-weight:500">${SENTIMENT_LABELS[r.sentiment] || r.sentiment}</span></td>
            <td>${r.sentiment_score != null ? r.sentiment_score.toFixed(2) : '-'}</td>
            <td>${formatTime(r.search_time)}</td>
        </tr>
    `).join('');

    renderPagination(allData.length);
}

function renderPagination(total) {
    const container = document.getElementById('sentiment-pagination');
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
    document.getElementById('filter-sentiment').value = '';
    document.getElementById('filter-start-date').value = '';
    document.getElementById('filter-end-date').value = '';
    refreshData();
}

function exportData() {
    const params = buildParams();
    params.set('format', 'csv');
    window.location.href = '/monitor/api/export?' + params.toString();
}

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
