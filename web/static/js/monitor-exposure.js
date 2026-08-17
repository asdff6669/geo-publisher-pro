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
    const data = await api('/monitor/api/exposure?' + params.toString());
    if (!data || !data.success) return;

    document.getElementById('total-phone').textContent = data.total_phone || 0;
    document.getElementById('total-website').textContent = data.total_website || 0;
    document.getElementById('total-exposure').textContent = (data.total_phone || 0) + (data.total_website || 0);
    document.getElementById('avg-daily').textContent = (data.avg_daily || 0).toFixed(1);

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

    renderTrendChart(data.trend || []);
    renderPlatformChart(data.platform_breakdown || []);
    allData = data.items || [];
    currentPage = 1;
    renderTable();
}

function renderTrendChart(trend) {
    const ctx = document.getElementById('exposureTrendChart');
    if (!ctx) return;
    const labels = trend.map(t => t.date);
    const phoneData = trend.map(t => t.phone || 0);
    const websiteData = trend.map(t => t.website || 0);

    if (trendChart) {
        trendChart.data.labels = labels;
        trendChart.data.datasets[0].data = phoneData;
        trendChart.data.datasets[1].data = websiteData;
        trendChart.update();
        return;
    }

    trendChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                { label: '电话曝光', data: phoneData, borderColor: '#3b82f6', backgroundColor: 'rgba(59,130,246,0.1)', fill: true, tension: 0.3 },
                { label: '网站曝光', data: websiteData, borderColor: '#10b981', backgroundColor: 'rgba(16,185,129,0.1)', fill: true, tension: 0.3 },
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
    const ctx = document.getElementById('platformExposureChart');
    if (!ctx) return;
    const labels = platformData.map(p => MONITOR_PLATFORMS[p.platform]?.name || p.platform);
    const phoneData = platformData.map(p => p.phone || 0);
    const websiteData = platformData.map(p => p.website || 0);
    const colors = ['#3b82f6','#f59e0b','#06b6d4','#8b5cf6','#10b981','#ef4444','#059669','#dc2626','#db2777','#00838f','#f9a825'];

    if (platformChart) {
        platformChart.data.labels = labels;
        platformChart.data.datasets[0].data = phoneData;
        platformChart.data.datasets[1].data = websiteData;
        platformChart.update();
        return;
    }

    platformChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [
                { label: '电话曝光', data: phoneData, backgroundColor: '#3b82f6', borderRadius: 4 },
                { label: '网站曝光', data: websiteData, backgroundColor: '#10b981', borderRadius: 4 },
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
    const tbody = document.getElementById('exposure-table');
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
            <td>${r.phone_exposure}</td>
            <td>${r.website_exposure}</td>
            <td>${formatTime(r.search_time)}</td>
        </tr>
    `).join('');

    renderPagination(allData.length);
}

function renderPagination(total) {
    const container = document.getElementById('exposure-pagination');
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
