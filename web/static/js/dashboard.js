/**
 * GEO System Dashboard - JavaScript Utilities
 * API wrapper, chart rendering, formatting, auto-refresh, modal helpers
 */

const API_BASE = '/api/v1';
const REFRESH_INTERVAL = 60000; // 60 seconds

// ========================
// API Call Wrapper
// ========================
const api = {
  async request(url, options = {}) {
    const defaultOptions = {
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      credentials: 'same-origin',
    };

    const config = { ...defaultOptions, ...options };
    config.headers = { ...defaultOptions.headers, ...options.headers };

    if (config.body && typeof config.body === 'object') {
      config.body = JSON.stringify(config.body);
    }

    try {
      const response = await fetch(`${API_BASE}${url}`, config);

      if (!response.ok) {
        const error = await response.json().catch(() => null);
        throw new ApiError(
          response.status,
          error?.message || `请求失败 (${response.status})`,
          error
        );
      }

      return await response.json();
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError(0, '网络连接失败，请检查网络设置', error);
    }
  },

  get(url, params = {}) {
    const queryString = new URLSearchParams(params).toString();
    const fullUrl = queryString ? `${url}?${queryString}` : url;
    return this.request(fullUrl, { method: 'GET' });
  },

  post(url, data = {}) {
    return this.request(url, { method: 'POST', body: data });
  },

  put(url, data = {}) {
    return this.request(url, { method: 'PUT', body: data });
  },

  delete(url) {
    return this.request(url, { method: 'DELETE' });
  },
};

class ApiError extends Error {
  constructor(status, message, data = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

// ========================
// Chart Rendering Functions
// ========================
const ChartRenderer = {
  _instances: {},

  destroy(chartId) {
    if (this._instances[chartId]) {
      this._instances[chartId].destroy();
      delete this._instances[chartId];
    }
  },

  destroyAll() {
    Object.keys(this._instances).forEach(id => this.destroy(id));
  },

  /**
   * Render a bar chart
   * @param {string} canvasId - Canvas element ID
   * @param {Object} options - { labels, datasets, title }
   */
  renderBarChart(canvasId, options) {
    this.destroy(canvasId);
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;

    this._instances[canvasId] = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: options.labels || [],
        datasets: options.datasets || [],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            display: options.datasets?.length > 1,
            position: 'top',
            labels: { font: { size: 12 }, padding: 12 },
          },
          title: options.title ? {
            display: true,
            text: options.title,
            font: { size: 14, weight: '600' },
            color: '#1f2937',
          } : { display: false },
          tooltip: {
            backgroundColor: 'rgba(0,0,0,0.8)',
            titleFont: { size: 13 },
            bodyFont: { size: 12 },
            padding: 10,
            cornerRadius: 6,
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { font: { size: 11 }, color: '#6b7280' },
          },
          y: {
            grid: { color: '#f3f4f6' },
            ticks: { font: { size: 11 }, color: '#6b7280' },
            beginAtZero: true,
          },
        },
        animation: { duration: 800, easing: 'easeOutQuart' },
      },
    });

    return this._instances[canvasId];
  },

  /**
   * Render a pie/doughnut chart
   * @param {string} canvasId - Canvas element ID
   * @param {Object} options - { labels, data, colors, title }
   */
  renderPieChart(canvasId, options) {
    this.destroy(canvasId);
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;

    const colors = options.colors || [
      '#1890ff', '#52c41a', '#faad14', '#ff4d4f', '#722ed1',
      '#13c2c2', '#eb2f96', '#fa8c16', '#a0d911', '#2f54eb',
    ];

    this._instances[canvasId] = new Chart(ctx, {
      type: options.type || 'doughnut',
      data: {
        labels: options.labels || [],
        datasets: [{
          data: options.data || [],
          backgroundColor: colors.slice(0, options.data?.length || 0),
          borderColor: '#ffffff',
          borderWidth: 2,
          hoverOffset: 8,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: options.type === 'doughnut' ? '60%' : 0,
        plugins: {
          legend: {
            position: options.legendPosition || 'right',
            labels: { font: { size: 12 }, padding: 12, usePointStyle: true },
          },
          title: options.title ? {
            display: true,
            text: options.title,
            font: { size: 14, weight: '600' },
            color: '#1f2937',
          } : { display: false },
          tooltip: {
            backgroundColor: 'rgba(0,0,0,0.8)',
            padding: 10,
            cornerRadius: 6,
            callbacks: {
              label: function(context) {
                const total = context.dataset.data.reduce((a, b) => a + b, 0);
                const percentage = total > 0 ? ((context.parsed / total) * 100).toFixed(1) : 0;
                return `${context.label}: ${context.parsed}% (${percentage}%)`;
              },
            },
          },
        },
        animation: { duration: 800, easing: 'easeOutQuart' },
      },
    });

    return this._instances[canvasId];
  },

  /**
   * Render a line chart
   * @param {string} canvasId - Canvas element ID
   * @param {Object} options - { labels, datasets, title }
   */
  renderLineChart(canvasId, options) {
    this.destroy(canvasId);
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;

    this._instances[canvasId] = new Chart(ctx, {
      type: 'line',
      data: {
        labels: options.labels || [],
        datasets: options.datasets || [],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            display: options.datasets?.length > 1,
            position: 'top',
            labels: { font: { size: 12 }, padding: 12 },
          },
          title: options.title ? {
            display: true,
            text: options.title,
            font: { size: 14, weight: '600' },
            color: '#1f2937',
          } : { display: false },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { font: { size: 11 }, color: '#6b7280' },
          },
          y: {
            grid: { color: '#f3f4f6' },
            ticks: { font: { size: 11 }, color: '#6b7280' },
            beginAtZero: true,
          },
        },
        elements: {
          line: { tension: 0.4 },
          point: { radius: 3, hoverRadius: 5 },
        },
        animation: { duration: 800, easing: 'easeOutQuart' },
      },
    });

    return this._instances[canvasId];
  },

  /**
   * Render horizontal bar chart for brand comparison
   */
  renderHorizontalBarChart(canvasId, options) {
    this.destroy(canvasId);
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;

    this._instances[canvasId] = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: options.labels || [],
        datasets: options.datasets || [],
      },
      options: {
        indexAxis: 'y',
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          title: options.title ? {
            display: true,
            text: options.title,
            font: { size: 14, weight: '600' },
            color: '#1f2937',
          } : { display: false },
          tooltip: {
            backgroundColor: 'rgba(0,0,0,0.8)',
            padding: 10,
            cornerRadius: 6,
          },
        },
        scales: {
          x: {
            grid: { color: '#f3f4f6' },
            ticks: { font: { size: 11 }, color: '#6b7280' },
            beginAtZero: true,
          },
          y: {
            grid: { display: false },
            ticks: { font: { size: 11 }, color: '#6b7280' },
          },
        },
        animation: { duration: 800, easing: 'easeOutQuart' },
      },
    });

    return this._instances[canvasId];
  },
};

// ========================
// Date Formatting
// ========================
const DateUtil = {
  format(date, format = 'YYYY-MM-DD') {
    const d = new Date(date);
    if (isNaN(d.getTime())) return '';

    const year = d.getFullYear();
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    const hours = String(d.getHours()).padStart(2, '0');
    const minutes = String(d.getMinutes()).padStart(2, '0');
    const seconds = String(d.getSeconds()).padStart(2, '0');

    return format
      .replace('YYYY', year)
      .replace('MM', month)
      .replace('DD', day)
      .replace('HH', hours)
      .replace('mm', minutes)
      .replace('ss', seconds);
  },

  formatShort(date) {
    return this.format(date, 'MM-DD');
  },

  formatDateTime(date) {
    return this.format(date, 'YYYY-MM-DD HH:mm');
  },

  formatRelative(date) {
    const now = new Date();
    const target = new Date(date);
    const diffMs = now - target;
    const diffSec = Math.floor(diffMs / 1000);
    const diffMin = Math.floor(diffSec / 60);
    const diffHour = Math.floor(diffMin / 60);
    const diffDay = Math.floor(diffHour / 24);

    if (diffSec < 60) return '刚刚';
    if (diffMin < 60) return `${diffMin}分钟前`;
    if (diffHour < 24) return `${diffHour}小时前`;
    if (diffDay < 30) return `${diffDay}天前`;
    return this.format(date);
  },

  getRange(days) {
    const end = new Date();
    const start = new Date();
    start.setDate(start.getDate() - days);
    return { start: this.format(start), end: this.format(end) };
  },

  getMonthRange(monthsAgo = 0) {
    const end = new Date();
    const start = new Date();
    start.setMonth(start.getMonth() - monthsAgo);
    start.setDate(1);
    return { start: this.format(start), end: this.format(end) };
  },
};

// ========================
// Number Formatting
// ========================
const NumberUtil = {
  format(num, decimals = 0) {
    if (num === null || num === undefined || isNaN(num)) return '-';
    return Number(num).toLocaleString('zh-CN', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  },

  formatCompact(num) {
    if (num === null || num === undefined || isNaN(num)) return '-';
    if (num >= 100000000) return (num / 100000000).toFixed(1) + '亿';
    if (num >= 10000) return (num / 10000).toFixed(1) + '万';
    if (num >= 1000) return (num / 1000).toFixed(1) + '千';
    return num.toString();
  },

  formatPercent(num, decimals = 1) {
    if (num === null || num === undefined || isNaN(num)) return '-';
    return `${Number(num).toFixed(decimals)}%`;
  },

  formatTrend(num) {
    if (num === null || num === undefined || isNaN(num)) return { text: '-', class: '' };
    if (num > 0) return { text: `+${num.toFixed(1)}%`, class: 'up' };
    if (num < 0) return { text: `${num.toFixed(1)}%`, class: 'down' };
    return { text: '0%', class: '' };
  },

  clamp(num, min, max) {
    return Math.min(Math.max(num, min), max);
  },
};

// ========================
// Auto-Refresh Logic
// ========================
const AutoRefresh = {
  _timers: {},

  /**
   * Start auto-refreshing a data fetcher
   * @param {string} key - Unique identifier for this refresh task
   * @param {Function} fetcher - Async function to call
   * @param {number} interval - Interval in milliseconds
   * @param {Function} onSuccess - Callback on success
   */
  start(key, fetcher, interval = REFRESH_INTERVAL, onSuccess) {
    this.stop(key);

    const execute = async () => {
      try {
        const data = await fetcher();
        if (onSuccess) onSuccess(data);
      } catch (error) {
        console.error(`AutoRefresh [${key}] failed:`, error);
      }
    };

    execute();
    this._timers[key] = setInterval(execute, interval);
  },

  stop(key) {
    if (this._timers[key]) {
      clearInterval(this._timers[key]);
      delete this._timers[key];
    }
  },

  stopAll() {
    Object.keys(this._timers).forEach(key => this.stop(key));
  },

  isRunning(key) {
    return !!this._timers[key];
  },
};

// ========================
// Modal Helpers
// ========================
const Modal = {
  _currentModal: null,

  /**
   * Show a modal dialog
   * @param {Object} options - { title, content, onConfirm, onCancel, confirmText, cancelText }
   */
  show(options = {}) {
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay show';
    overlay.id = `modal-${Date.now()}`;

    overlay.innerHTML = `
      <div class="modal-dialog">
        <div class="modal-header">
          <h3>${options.title || '提示'}</h3>
          <button class="modal-close" data-action="close">&times;</button>
        </div>
        <div class="modal-body">
          ${options.content || ''}
        </div>
        ${options.hideFooter ? '' : `
          <div class="modal-footer">
            <button class="btn btn-outline" data-action="cancel">${options.cancelText || '取消'}</button>
            <button class="btn btn-primary" data-action="confirm">${options.confirmText || '确定'}</button>
          </div>
        `}
      </div>
    `;

    document.body.appendChild(overlay);
    this._currentModal = overlay;

    requestAnimationFrame(() => overlay.classList.add('show'));

    const close = () => this.close(overlay.id);

    overlay.querySelector('[data-action="close"]').addEventListener('click', close);
    overlay.querySelector('[data-action="cancel"]').addEventListener('click', () => {
      if (options.onCancel) options.onCancel();
      close();
    });
    overlay.querySelector('[data-action="confirm"]').addEventListener('click', () => {
      if (options.onConfirm) options.onConfirm();
      if (!options.keepOpenOnConfirm) close();
    });

    overlay.addEventListener('click', (e) => {
      if (e.target === overlay && options.closeOnOverlay !== false) {
        close();
      }
    });

    return overlay.id;
  },

  close(modalId) {
    const overlay = document.getElementById(modalId);
    if (overlay) {
      overlay.classList.remove('show');
      setTimeout(() => overlay.remove(), 200);
    }
    if (this._currentModal?.id === modalId) {
      this._currentModal = null;
    }
  },

  closeCurrent() {
    if (this._currentModal) {
      this.close(this._currentModal.id);
    }
  },

  confirm(title, content, onConfirm) {
    return this.show({
      title,
      content: `<p>${content}</p>`,
      onConfirm,
      confirmText: '确定',
      cancelText: '取消',
    });
  },

  alert(title, content) {
    return this.show({
      title,
      content: `<p>${content}</p>`,
      confirmText: '知道了',
      hideFooter: false,
    });
  },

  /**
   * Show a loading modal
   */
  loading(message = '加载中...') {
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay show';
    overlay.id = `modal-loading-${Date.now()}`;
    overlay.innerHTML = `
      <div class="modal-dialog" style="max-width: 200px; text-align: center;">
        <div class="modal-body" style="padding: 32px;">
          <div class="spinner" style="margin: 0 auto 12px; width: 32px; height: 32px; border-width: 3px;"></div>
          <p style="font-size: 14px; color: #6b7280;">${message}</p>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);
    return overlay.id;
  },
};

// ========================
// Pagination Helper
// ========================
const Pagination = {
  /**
   * Render pagination controls
   * @param {HTMLElement} container - Container element
   * @param {number} total - Total items
   * @param {number} currentPage - Current page (1-based)
   * @param {number} pageSize - Items per page
   * @param {Function} onPageChange - Callback(page)
   */
  render(container, total, currentPage, pageSize, onPageChange) {
    const totalPages = Math.ceil(total / pageSize);
    if (totalPages <= 1) {
      container.innerHTML = '';
      return;
    }

    let html = '';

    html += `<button ${currentPage <= 1 ? 'disabled' : ''} data-page="${currentPage - 1}">‹</button>`;

    const maxVisible = 7;
    let startPage = Math.max(1, currentPage - Math.floor(maxVisible / 2));
    let endPage = Math.min(totalPages, startPage + maxVisible - 1);
    startPage = Math.max(1, endPage - maxVisible + 1);

    if (startPage > 1) {
      html += `<button data-page="1">1</button>`;
      if (startPage > 2) {
        html += `<button disabled>...</button>`;
      }
    }

    for (let i = startPage; i <= endPage; i++) {
      html += `<button class="${i === currentPage ? 'active' : ''}" data-page="${i}">${i}</button>`;
    }

    if (endPage < totalPages) {
      if (endPage < totalPages - 1) {
        html += `<button disabled>...</button>`;
      }
      html += `<button data-page="${totalPages}">${totalPages}</button>`;
    }

    html += `<button ${currentPage >= totalPages ? 'disabled' : ''} data-page="${currentPage + 1}">›</button>`;
    html += `<span class="pagination-info">共 ${total} 条，${pageSize} 条/页</span>`;

    container.innerHTML = html;

    container.querySelectorAll('button[data-page]').forEach(btn => {
      btn.addEventListener('click', () => {
        const page = parseInt(btn.dataset.page);
        if (page >= 1 && page <= totalPages && page !== currentPage) {
          onPageChange(page);
        }
      });
    });
  },
};

// ========================
// Table Rendering Helper
// ========================
const TableHelper = {
  /**
   * Render a data table with pagination
   */
  renderWithPagination(config) {
    const { tableBody, paginationContainer, columns, data, pageSize = 10, page = 1, onRowClick } = config;

    const start = (page - 1) * pageSize;
    const end = start + pageSize;
    const pageData = data.slice(start, end);

    let html = '';
    pageData.forEach((row, index) => {
      const rowHtml = columns.map(col => {
        const value = col.render ? col.render(row, start + index) : (row[col.key] ?? '-');
        return `<td>${value}</td>`;
      }).join('');

      html += `<tr data-row-index="${start + index}">${rowHtml}</tr>`;
    });

    if (pageData.length === 0) {
      html = `<tr><td colspan="${columns.length}"><div class="empty-state"><div class="empty-icon">📭</div><div class="empty-text">暂无数据</div></div></td></tr>`;
    }

    tableBody.innerHTML = html;

    if (paginationContainer) {
      Pagination.render(paginationContainer, data.length, page, pageSize, (newPage) => {
        config.page = newPage;
        this.renderWithPagination(config);
      });
    }

    if (onRowClick) {
      tableBody.querySelectorAll('tr[data-row-index]').forEach(tr => {
        tr.style.cursor = 'pointer';
        tr.addEventListener('click', () => {
          onRowClick(data[parseInt(tr.dataset.rowIndex)]);
        });
      });
    }
  },
};

// ========================
// Difficulty Level Helper
// ========================
const DifficultyHelper = {
  getLevel(score) {
    if (score <= 33) return { level: 'low', label: '低', class: 'difficulty-low' };
    if (score <= 66) return { level: 'medium', label: '中', class: 'difficulty-medium' };
    return { level: 'high', label: '高', class: 'difficulty-high' };
  },

  render(score) {
    const { label, level } = this.getLevel(score);
    return `
      <div class="difficulty-bar ${level}">
        <div class="bar-track">
          <div class="bar-fill" style="width: ${score}%"></div>
        </div>
        <span class="bar-label">${label}</span>
      </div>
    `;
  },
};

// ========================
// Notification Toast
// ========================
const Toast = {
  container: null,

  _init() {
    if (!this.container) {
      this.container = document.createElement('div');
      this.container.id = 'toast-container';
      this.container.style.cssText = `
        position: fixed; top: 76px; right: 24px; z-index: 3000;
        display: flex; flex-direction: column; gap: 8px;
      `;
      document.body.appendChild(this.container);
    }
  },

  show(message, type = 'info', duration = 3000) {
    this._init();

    const icons = {
      success: '✅',
      error: '❌',
      warning: '⚠️',
      info: 'ℹ️',
    };

    const colors = {
      success: { bg: '#f6ffed', border: '#b7eb8f', color: '#52c41a' },
      error: { bg: '#fff2f0', border: '#ffccc7', color: '#ff4d4f' },
      warning: { bg: '#fffbe6', border: '#ffe58f', color: '#faad14' },
      info: { bg: '#e6f7ff', border: '#91d5ff', color: '#1890ff' },
    };

    const style = colors[type] || colors.info;

    const toast = document.createElement('div');
    toast.style.cssText = `
      display: flex; align-items: center; gap: 8px;
      padding: 12px 16px; border-radius: 8px;
      background: ${style.bg}; border: 1px solid ${style.border};
      box-shadow: 0 4px 12px rgba(0,0,0,0.1);
      font-size: 14px; color: ${style.color};
      animation: slideInRight 0.3s ease;
      min-width: 240px; max-width: 400px;
    `;

    toast.innerHTML = `<span>${icons[type]}</span><span>${message}</span>`;
    this.container.appendChild(toast);

    setTimeout(() => {
      toast.style.animation = 'slideOutRight 0.3s ease';
      setTimeout(() => toast.remove(), 300);
    }, duration);
  },

  success(message) { this.show(message, 'success'); },
  error(message) { this.show(message, 'error'); },
  warning(message) { this.show(message, 'warning'); },
  info(message) { this.show(message, 'info'); },
};

// Add toast animations
const toastStyle = document.createElement('style');
toastStyle.textContent = `
  @keyframes slideInRight {
    from { transform: translateX(100%); opacity: 0; }
    to { transform: translateX(0); opacity: 1; }
  }
  @keyframes slideOutRight {
    from { transform: translateX(0); opacity: 1; }
    to { transform: translateX(100%); opacity: 0; }
  }
`;
document.head.appendChild(toastStyle);

// ========================
// Export
// ========================
window.GEOSystem = {
  api,
  ApiError,
  ChartRenderer,
  DateUtil,
  NumberUtil,
  AutoRefresh,
  Modal,
  Pagination,
  TableHelper,
  DifficultyHelper,
  Toast,
};
