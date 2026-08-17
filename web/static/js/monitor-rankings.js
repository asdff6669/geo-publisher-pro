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

let distChart = null;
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
    const brand = document.getElementById('filter-brand').value;
    const startDate = document.getElementById('filter-start-date').value;
    const endDate = document.getElementById('filter-end-date').value;
    if (platform) params.set('platform', platform);
    if (brand) params.set('brand', brand);
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    return params;
}

async function refreshData() {
    const params = buildParams();
    const data = await api('/monitor/api/rankings?' + params.toString());
    if (!data || !data.success) return;

    document.getElementById('top1-count').textContent = data.top1_count || 0;
    document.getElementById('top5-count').textContent = data.top5_count || 0;
    document.getElementById('top10-count').textContent = data.top10_count || 0;
    document.getElementById('top20-count').textContent = data.top20_count || 0;

    // Populate brand filter
    const brandSelect = document.getElementById('filter-brand');
    const currentBrand = brandSelect.value;
    brandSelect.innerHTML = '<option value="">全部品牌</option>';
    (data.brands || []).forEach(b => {
        const opt = document.createElement('option');
        opt.value = b;
        opt.textContent = b;
        brandSelect.appendChild(opt);
    });
    brandSelect.value = currentBrand;

    renderDistChart(data.distribution || {});
    renderTrendChart(data.trend || []);
    renderPlatformChart(data.platform_comparison || []);
    allData = data.items || [];
    currentPage = 1;
    renderTable();
}

function renderDistChart(dist) {
    const ctx = document.getElementById('rankDistChart');
    if (!ctx) return;
    const labels = ['TOP1', 'TOP2', 'TOP3', 'TOP4', 'TOP5', 'TOP10', 'TOP20'];
    const data = [dist.top1||0, dist.top2||0, dist.top3||0, dist.top4||0, dist.top5||0, dist.top10||0, dist.top20||0];

    if (distChart) {
        distChart.data.datasets[0].data = data;
        distChart.update();
        return;
    }

    distChart = new Chart(ctx, {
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
            responsive: true, maintainAspectRatio: false,
            scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } },
            plugins: { legend: { display: false } },
        },
    });
}

function renderTrendChart(trend) {
    const ctx = document.getElementById('rankTrendChart');
    if (!ctx) return;
    const labels = trend.map(t => t.date);
    const top1 = trend.map(t => t.top1 || 0);
    const top5 = trend.map(t => t.top5 || 0);
    const top10 = trend.map(t => t.top10 || 0);
    const top20 = trend.map(t => t.top20 || 0);

    if (trendChart) {
        trendChart.data.labels = labels;
        trendChart.data.datasets[0].data = top1;
        trendChart.data.datasets[1].data = top5;
        trendChart.data.datasets[2].data = top10;
        trendChart.data.datasets[3].data = top20;
        trendChart.update();
        return;
    }

    trendChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                { label: 'TOP1', data: top1, borderColor: '#f59e0b', backgroundColor: 'rgba(245,158,11,0.1)', fill: true, tension: 0.3 },
                { label: 'TOP5', data: top5, borderColor: '#3b82f6', backgroundColor: 'rgba(59,130,246,0.1)', fill: true, tension: 0.3 },
                { label: 'TOP10', data: top10, borderColor: '#10b981', backgroundColor: 'rgba(16,185,129,0.1)', fill: true, tension: 0.3 },
                { label: 'TOP20', data: top20, borderColor: '#8b5cf6', backgroundColor: 'rgba(139,92,246,0.1)', fill: true, tension: 0.3 },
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
    const ctx = document.getElementById('platformRankChart');
    if (!ctx) return;
    const labels = platformData.map(p => MONITOR_PLATFORMS[p.platform]?.name || p.platform);
    const top1 = platformData.map(p => p.top1 || 0);
    const top5 = platformData.map(p => p.top5 || 0);
    const top10 = platformData.map(p => p.top10 || 0);

    if (platformChart) {
        platformChart.data.labels = labels;
        platformChart.data.datasets[0].data = top1;
        platformChart.data.datasets[1].data = top5;
        platformChart.data.datasets[2].data = top10;
        platformChart.update();
        return;
    }

    platformChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [
                { label: 'TOP1', data: top1, backgroundColor: '#f59e0b', borderRadius: 4 },
                { label: 'TOP5', data: top5, backgroundColor: '#3b82f6', borderRadius: 4 },
                { label: 'TOP10', data: top10, backgroundColor: '#10b981', borderRadius: 4 },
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
    const tbody = document.getElementById('rankings-table');
    const start = (currentPage - 1) * pageSize;
    const pageData = allData.slice(start, start + pageSize);

    if (!pageData.length) {
        tbody.innerHTML = '<tr><td colspan="8" class="empty-state">暂无数据</td></tr>';
        renderPagination(0);
        return;
    }

    tbody.innerHTML = pageData.map(r => `
        <tr>
            <td>${escapeHtml(r.keyword)}</td>
            <td>${escapeHtml(r.brand)}</td>
            <td><span class="platform-badge ${r.platform}">${MONITOR_PLATFORMS[r.platform]?.icon || '🔹'} ${MONITOR_PLATFORMS[r.platform]?.name || r.platform}</span></td>
            <td>${r.top1}</td>
            <td>${r.top5}</td>
            <td>${r.top10}</td>
            <td>${r.top20}</td>
            <td>${formatTime(r.search_time)}</td>
        </tr>
    `).join('');

    renderPagination(allData.length);
}

function renderPagination(total) {
    const container = document.getElementById('rankings-pagination');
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
    document.getElementById('filter-brand').value = '';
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
