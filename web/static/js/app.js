var API = '';
var currentIndustry = null;
var currentUser = null;

// HTML 转义工具（参照 monitor.js 的 escapeHtml 做法），用于拼接服务端数据前统一转义
function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  var div = document.createElement('div');
  div.textContent = String(str);
  return div.innerHTML;
}

// 属性/inline 事件上下文转义：先 escapeHtml，再对单双引号做实体处理
function escapeAttr(str) {
  return escapeHtml(str).replace(/'/g, '&#39;').replace(/"/g, '&quot;');
}

document.addEventListener('DOMContentLoaded', function() {
  bindNav();
  loadPage('dashboard');
  checkApiStatus();
  loadUserInfo();
});

function loadUserInfo() {
  apiCall('/auth/me').then(function(res) {
    if (res && res.success && res.user) {
      currentUser = res.user;
      var el = document.getElementById('userInfo');
      if (el) {
        el.innerHTML = '<span style="color:var(--success)">' + escapeHtml(res.user.display_name || res.user.username) + '</span>';
      }
    }
  });
}

function doLogout() {
  fetch('/auth/logout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin' }).then(function() {
    window.location.href = '/auth/page';
  });
}

function bindNav() {
  var items = document.querySelectorAll('.nav-item');
  for (var i = 0; i < items.length; i++) {
    items[i].addEventListener('click', function(e) {
      e.preventDefault();
      var allItems = document.querySelectorAll('.nav-item');
      for (var j = 0; j < allItems.length; j++) {
        allItems[j].classList.remove('active');
      }
      this.classList.add('active');
      loadPage(this.dataset.page);
    });
  }
}

function loadPage(page) {
  var titleMap = {
    dashboard: '控制面板', industries: '行业管理', accounts: '账号矩阵', knowledge: '知识库',
    content: '内容生成', publish: '发布管理', monitor: 'AI收录监测', settings: '系统设置'
  };
  document.querySelector('.page-title').textContent = titleMap[page] || page;
  var area = document.getElementById('contentArea');
  area.innerHTML = '<p style="color:var(--text-secondary)">加载中...</p>';
  try {
    switch (page) {
      case 'dashboard': renderDashboard(area); break;
      case 'industries': renderIndustries(area); break;
      case 'accounts': renderAccounts(area); break;
      case 'knowledge': renderKnowledge(area); break;
      case 'content': renderContent(area); break;
      case 'publish': renderPublish(area); break;
      case 'monitor': renderMonitor(area); break;
      case 'settings': renderSettings(area); break;
      default: area.innerHTML = '<p style="color:var(--text-secondary)">页面不存在</p>';
    }
  } catch (e) {
    area.innerHTML = '<p style="color:var(--danger)">加载失败: ' + e.message + '</p>';
  }
}

function toast(msg, type) {
  type = type || 'info';
  var el = document.createElement('div');
  el.className = 'toast toast-' + type;
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(function() { el.remove(); }, 3000);
}

function apiCall(url, options) {
  options = options || {};
  var fetchOptions = {
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin'
  };
  if (options.method) fetchOptions.method = options.method;
  if (options.body) fetchOptions.body = options.body;
  return fetch(API + url, fetchOptions)
    .then(function(res) {
      if (res.status === 401) {
        window.location.href = '/auth/page';
        return { success: false, detail: 'HTTP 401' };
      }
      if (!res.ok) {
        return { success: false, detail: 'HTTP ' + res.status };
      }
      return res.json();
    })
    .catch(function(e) {
      return { success: false, detail: e.message };
    });
}

function checkApiStatus() {
  apiCall('/settings').then(function(res) {
    var el = document.getElementById('apiStatus');
    if (!el) return;
    if (res && res.api_key_configured) {
      el.innerHTML = '● API 已配置 (' + escapeHtml(res.api_key_prefix || '') + ')';
      el.className = 'api-status online';
    } else {
      el.textContent = '● API 未配置';
      el.className = 'api-status offline';
    }
  });
}

function renderDashboard(area) {
  apiCall('/stats').then(function(stats) {
    var data = stats.success ? stats : { industries: 0, products: 0, contents: 0, published: 0 };
    area.innerHTML = '<div class="stats-grid">' +
      '<div class="stat-card"><div class="stat-value">' + data.industries + '</div><div class="stat-label">行业数</div></div>' +
      '<div class="stat-card"><div class="stat-value">' + data.products + '</div><div class="stat-label">产品数</div></div>' +
      '<div class="stat-card"><div class="stat-value">' + data.contents + '</div><div class="stat-label">已生成内容</div></div>' +
      '<div class="stat-card"><div class="stat-value">' + data.published + '</div><div class="stat-label">已发布</div></div>' +
      '</div>' +
      '<div class="card"><div class="card-title">欢迎使用 GEO Publisher Pro</div>' +
      '<p style="color:var(--text-secondary);line-height:1.8">AI 搜索引擎优化内容发布平台。<br>' +
      '1. 在「系统设置」中配置 DeepSeek API Key<br>' +
      '2. 在「行业管理」中创建行业模板<br>' +
      '3. 在「知识库」中添加产品数据<br>' +
      '4. 在「内容生成」中创建 AI 优化内容<br>' +
      '5. 在「发布管理」中一键发布到多平台</p></div>' +
      '<div class="card"><div class="card-title">最近生成内容</div><div id="recentContents"><p style="color:var(--text-secondary)">加载中...</p></div></div>';
    return apiCall('/contents');
  }).then(function(contentsRes) {
    if (!contentsRes) return;
    var recentEl = document.getElementById('recentContents');
    if (!recentEl) return;
    if (contentsRes.success && contentsRes.contents && contentsRes.contents.length > 0) {
      var recent = contentsRes.contents.slice(0, 5);
      var html = '<table class="table"><thead><tr><th>标题</th><th>行业</th><th>评分</th><th>时间</th></tr></thead><tbody>';
      for (var i = 0; i < recent.length; i++) {
        var c = recent[i];
        var score = (c.score || 0).toFixed(2);
        var scoreColor = (c.score || 0) >= 0.85 ? 'var(--success)' : (c.score || 0) >= 0.65 ? 'var(--warning)' : 'var(--danger)';
        html += '<tr><td>' + escapeHtml(c.title || '') + '</td><td>' + escapeHtml(c.industry_id || '') + '</td><td style="color:' + scoreColor + '">' + escapeHtml(c.grade || 'N/A') + ' (' + score + ')</td><td>' + escapeHtml(c.created_at || '') + '</td></tr>';
      }
      html += '</tbody></table>';
      recentEl.innerHTML = html;
    } else {
      recentEl.innerHTML = '<p style="color:var(--text-secondary)">暂无内容。去「内容生成」创建第一篇内容吧！</p>';
    }
  });
}

function renderIndustries(area) {
  apiCall('/industries').then(function(data) {
    var registry = data.registry || [];
    var cardsHtml = '';
    for (var i = 0; i < registry.length; i++) {
      var ind = registry[i];
      cardsHtml += '<div class="card industry-card" data-id="' + escapeAttr(ind.id) + '" onclick="selectIndustry(\'' + escapeAttr(ind.id) + '\')">' +
        '<div class="card-title">' + escapeHtml(ind.name) + '</div>' +
        '<p style="color:var(--text-secondary);font-size:13px;margin:8px 0">' + escapeHtml(ind.description || '无描述') + '</p>' +
        '<div style="display:flex;gap:8px;flex-wrap:wrap">' +
        '<span class="tag tag-blue">产品: ' + (ind.product_count || 0) + '</span>' +
        '<span class="tag tag-green">关键词: ' + (ind.keywords || []).length + '</span></div></div>';
    }
    area.innerHTML = '<div class="card"><div class="card-title">创建新行业</div>' +
      '<div class="form-group"><label class="form-label">行业名称</label><input class="form-input" id="industryName" placeholder="例如: 工业废水处理设备"></div>' +
      '<div class="form-group"><label class="form-label">行业描述</label><textarea class="form-input" id="industryDesc" rows="2" placeholder="简要描述行业特点..."></textarea></div>' +
      '<div class="form-group"><label class="form-label">示例产品（逗号分隔）</label><input class="form-input" id="sampleProducts" placeholder="产品A, 产品B, 产品C"></div>' +
      '<button class="btn btn-primary" id="createIndustryBtn">AI 智能创建行业模板</button></div>' +
      '<div class="industries-grid" id="industriesGrid">' + (cardsHtml || '<p style="color:var(--text-secondary);grid-column:1/-1">暂无行业模板。使用上方表单创建第一个行业。</p>') + '</div>';
    document.getElementById('createIndustryBtn').addEventListener('click', function() {
      var name = document.getElementById('industryName').value.trim();
      var desc = document.getElementById('industryDesc').value.trim();
      var products = document.getElementById('sampleProducts').value.split(',').map(function(s) { return s.trim(); }).filter(Boolean);
      if (!name) { toast('请输入行业名称', 'error'); return; }
      toast('AI 正在生成行业模板...', 'info');
      apiCall('/industries/create', { method: 'POST', body: JSON.stringify({ industry_name: name, description: desc, sample_products: products }) }).then(function(res) {
        if (res.success) {
          toast('行业模板创建成功！', 'success');
          document.getElementById('industryName').value = '';
          document.getElementById('industryDesc').value = '';
          document.getElementById('sampleProducts').value = '';
          renderIndustries(area);
        } else {
          toast('创建失败: ' + (res.detail || '未知错误'), 'error');
        }
      });
    });
  });
}

function selectIndustry(industryId) {
  var cards = document.querySelectorAll('.industry-card');
  for (var i = 0; i < cards.length; i++) { cards[i].classList.remove('selected'); }
  var card = document.querySelector('.industry-card[data-id="' + industryId + '"]');
  if (card) card.classList.add('selected');
  currentIndustry = industryId;
  toast('已选择行业: ' + industryId, 'info');
}

// ===== 账号矩阵（多账号管理） =====
var PLATFORM_NAMES = { baijiahao: '百家号', sohu: '搜狐号', cnblogs: '博客园', csdn: 'CSDN', zhihu: '知乎', toutiao: '头条号' };
var PLATFORMS_DEFAULT_ORDER = ['baijiahao', 'sohu', 'cnblogs', 'csdn', 'zhihu', 'toutiao'];
// 浏览器（cookie）类平台：凭据通过登录脚本获取，此处只维护账号备注信息
var BROWSER_PLATFORMS = ['baijiahao', 'sohu', 'csdn', 'zhihu', 'toutiao'];
var _accountClientsCache = {};   // client_id -> 客户名称（发布记录「类目」列用）
var _accountsMatrixCache = null; // 最近一次矩阵数据（账号弹窗读取详情用）

function _accountStatusBadge(status) {
  if (status === 'active') return '<span class="tag tag-green">🟢 正常</span>';
  if (status === 'expiring') return '<span class="tag tag-yellow">🟡 快过期</span>';
  if (status === 'expired' || status === 'login_required') return '<span class="tag tag-red">🔴 失效/需登录</span>';
  return '<span class="tag" style="background:rgba(107,114,128,0.12);color:#6b7280">⚪ 未配置</span>';
}

function renderAccounts(area) {
  apiCall('/accounts/matrix').then(function(res) {
    if (!res || !res.success) {
      area.innerHTML = '<div class="card"><div class="card-title">账号矩阵</div>' +
        '<p style="color:var(--danger)">加载失败: ' + escapeHtml((res && res.detail) || '未知错误') + '</p></div>';
      return;
    }
    var matrix = res.matrix || [];
    var platforms = res.platforms_order || PLATFORMS_DEFAULT_ORDER;
    _accountsMatrixCache = { matrix: matrix, platforms: platforms };
    _accountClientsCache = {};
    var i, j;
    for (i = 0; i < matrix.length; i++) { _accountClientsCache[matrix[i].id] = matrix[i].name || matrix[i].id; }

    var headHtml = '<tr><th style="min-width:160px">客户 / 类目</th>';
    for (i = 0; i < platforms.length; i++) { headHtml += '<th>' + escapeHtml(PLATFORM_NAMES[platforms[i]] || platforms[i]) + '</th>'; }
    headHtml += '<th>操作</th></tr>';

    var rowsHtml = '';
    for (i = 0; i < matrix.length; i++) {
      var c = matrix[i];
      var subLine = c.id + (c.phone ? ' · ' + c.phone : '');
      rowsHtml += '<tr><td><div style="font-weight:500">' + escapeHtml(c.name || c.id) + '</div>' +
        '<div style="font-size:12px;color:var(--text-secondary)">' + escapeHtml(subLine) + '</div>' +
        (c.note ? '<div style="font-size:12px;color:var(--text-secondary)">' + escapeHtml(c.note) + '</div>' : '') + '</td>';
      var accounts = c.accounts || {};
      for (j = 0; j < platforms.length; j++) {
        var p = platforms[j];
        var acc = accounts[p] || { status: 'not_configured' };
        rowsHtml += '<td style="cursor:pointer" title="点击管理该账号" onclick="openAccountModal(\'' + escapeAttr(c.id) + '\',\'' + escapeAttr(p) + '\')">' +
          _accountStatusBadge(acc.status) +
          (acc.username ? '<div style="font-size:12px;color:var(--text-secondary);margin-top:2px">' + escapeHtml(acc.username) + '</div>' : '') + '</td>';
      }
      rowsHtml += '<td><button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;color:var(--danger)" onclick="deleteAccountClient(\'' + escapeAttr(c.id) + '\',\'' + escapeAttr(c.name || c.id) + '\')">删除</button></td></tr>';
    }

    area.innerHTML = '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">' +
      '<div class="card-title" style="margin:0">账号矩阵（客户/类目 × 平台）</div>' +
      '<button class="btn btn-primary" id="addClientBtn">+ 添加客户/类目</button></div>' +
      (matrix.length === 0
        ? '<p style="color:var(--text-secondary)">暂无客户/类目，点击右上角「+ 添加客户/类目」创建第一个。</p>'
        : '<div style="overflow-x:auto"><table class="table"><thead>' + headHtml + '</thead><tbody>' + rowsHtml + '</tbody></table></div>') +
      '</div>';
    document.getElementById('addClientBtn').addEventListener('click', showAddClientModal);
  });
}

function showAddClientModal() {
  var body = '<div class="form-group"><label class="form-label">客户 ID（英文/拼音，创建后不可改）</label><input class="form-input" id="newClientId" placeholder="例如: youguanche"></div>' +
    '<div class="form-group"><label class="form-label">名称</label><input class="form-input" id="newClientName" placeholder="例如: 油罐车"></div>' +
    '<div class="form-group"><label class="form-label">手机号</label><input class="form-input" id="newClientPhone" placeholder="选填"></div>' +
    '<div class="form-group"><label class="form-label">备注</label><textarea class="form-input" id="newClientNote" rows="2" placeholder="选填"></textarea></div>';
  showModal('添加客户/类目', body, function() {
    var id = document.getElementById('newClientId').value.trim();
    var name = document.getElementById('newClientName').value.trim();
    if (!id) { toast('请输入客户 ID', 'error'); return; }
    if (!/^[a-zA-Z][a-zA-Z0-9_-]*$/.test(id)) { toast('ID 需为英文/拼音（字母开头，可含数字、-、_）', 'error'); return; }
    if (!name) { toast('请输入名称', 'error'); return; }
    apiCall('/accounts/clients', { method: 'POST', body: JSON.stringify({
      id: id, name: name,
      phone: document.getElementById('newClientPhone').value.trim(),
      note: document.getElementById('newClientNote').value.trim()
    }) }).then(function(res) {
      if (res && res.success) { toast('客户已添加', 'success'); closeModal(); renderAccounts(document.getElementById('contentArea')); }
      else { toast('添加失败: ' + ((res && res.detail) || '未知错误'), 'error'); }
    });
  });
}

function deleteAccountClient(cid, name) {
  if (!confirm('确认删除客户「' + name + '」？该客户下所有平台账号配置将一并删除。')) return;
  apiCall('/accounts/clients/' + encodeURIComponent(cid), { method: 'DELETE' }).then(function(res) {
    if (res && res.success) { toast('客户已删除', 'success'); renderAccounts(document.getElementById('contentArea')); }
    else { toast('删除失败: ' + ((res && res.detail) || '未知错误'), 'error'); }
  });
}

function openAccountModal(cid, platform) {
  var cache = _accountsMatrixCache || { matrix: [], platforms: PLATFORMS_DEFAULT_ORDER };
  var client = null;
  for (var i = 0; i < cache.matrix.length; i++) { if (cache.matrix[i].id === cid) { client = cache.matrix[i]; break; } }
  var acc = (client && client.accounts && client.accounts[platform]) || { status: 'not_configured' };
  var pName = PLATFORM_NAMES[platform] || platform;
  var isBrowser = BROWSER_PLATFORMS.indexOf(platform) >= 0;

  var body = '<div style="margin-bottom:12px">' + _accountStatusBadge(acc.status) +
    '<div style="font-size:13px;color:var(--text-secondary);margin-top:8px;line-height:1.8">' +
    '到期时间: ' + escapeHtml(acc.expires_at || '未知') + '<br>' +
    '状态详情: ' + escapeHtml(acc.detail || '无') + '</div>' +
    '<button class="btn btn-secondary" id="accCheckBtn" style="margin-top:8px;font-size:13px">🔄 重新检测状态</button></div>' +
    '<div style="border-top:1px solid var(--border);padding-top:12px">' +
    '<div class="form-group"><label class="form-label">账号用户名</label><input class="form-input" id="accUsername" value="' + escapeAttr(acc.username || '') + '" placeholder="平台登录用户名"></div>' +
    '<div class="form-group"><label class="form-label">手机号</label><input class="form-input" id="accPhone" value="' + escapeAttr(acc.phone || '') + '" placeholder="选填"></div>';
  if (platform === 'cnblogs') {
    body += '<div class="form-group"><label class="form-label">博客名 (blogname)</label><input class="form-input" id="accBlogname" value="' + escapeAttr(acc.blogname || '') + '" placeholder="MetaWeblog 博客名"></div>' +
      '<div class="form-group"><label class="form-label">访问令牌 (token)</label><input class="form-input" id="accToken" type="password" value="' + escapeAttr(acc.token || '') + '" placeholder="MetaWeblog 访问令牌"></div>';
  }
  if (isBrowser) {
    body += '<p style="font-size:12px;color:var(--warning);margin:4px 0">💡 凭据通过登录脚本获取，此处仅维护账号备注信息。</p>';
  }
  body += '</div>' +
    '<div style="margin-top:12px;text-align:left"><button class="btn btn-secondary" id="accDeleteBtn" style="font-size:13px;color:var(--danger)">删除该账号配置</button></div>';

  showModal(escapeHtml(pName) + ' - ' + escapeHtml(client ? (client.name || cid) : cid), body, function() {
    var payload = {
      username: document.getElementById('accUsername').value.trim(),
      phone: document.getElementById('accPhone').value.trim()
    };
    if (platform === 'cnblogs') {
      payload.blogname = document.getElementById('accBlogname').value.trim();
      payload.token = document.getElementById('accToken').value.trim();
    }
    apiCall('/accounts/clients/' + encodeURIComponent(cid) + '/accounts/' + encodeURIComponent(platform), { method: 'PUT', body: JSON.stringify(payload) }).then(function(res) {
      if (res && res.success) { toast('账号信息已保存', 'success'); closeModal(); renderAccounts(document.getElementById('contentArea')); }
      else { toast('保存失败: ' + ((res && res.detail) || '未知错误'), 'error'); }
    });
  });

  document.getElementById('accCheckBtn').addEventListener('click', function() {
    var btn = this;
    btn.disabled = true;
    btn.textContent = '检测中...';
    apiCall('/accounts/check/' + encodeURIComponent(cid) + '/' + encodeURIComponent(platform)).then(function(res) {
      btn.disabled = false;
      btn.textContent = '🔄 重新检测状态';
      if (res && res.success) {
        toast('检测完成: ' + (res.status || '已刷新'), 'success');
        closeModal();
        renderAccounts(document.getElementById('contentArea'));
      } else {
        toast('检测失败: ' + ((res && res.detail) || '未知错误'), 'error');
      }
    });
  });
  document.getElementById('accDeleteBtn').addEventListener('click', function() {
    if (!confirm('确认删除该平台账号配置？对应 cookies 文件将一并移除。')) return;
    apiCall('/accounts/clients/' + encodeURIComponent(cid) + '/accounts/' + encodeURIComponent(platform), { method: 'DELETE' }).then(function(res) {
      if (res && res.success) { toast('账号配置已删除', 'success'); closeModal(); renderAccounts(document.getElementById('contentArea')); }
      else { toast('删除失败: ' + ((res && res.detail) || '未知错误'), 'error'); }
    });
  });
}

function renderKnowledge(area) {
  apiCall('/industries').then(function(data) {
    var registry = data.registry || [];
    var industries = registry.map(function(i) { return { id: i.id, name: i.name }; });
    var opts = '';
    for (var i = 0; i < industries.length; i++) {
      opts += '<option value="' + escapeAttr(industries[i].id) + '">' + escapeHtml(industries[i].name) + '</option>';
    }
    area.innerHTML = '<div class="card"><div class="card-title">选择行业</div>' +
      '<div class="form-group"><label class="form-label">当前行业</label><select class="form-input" id="knowledgeIndustry"><option value="">-- 请选择 --</option>' + opts + '</select></div></div>' +
      '<div class="card"><div class="card-title">产品列表</div><div id="productsList"><p style="color:var(--text-secondary)">请先选择行业</p></div></div>' +
      '<div class="card"><div class="card-title">添加产品</div>' +
      '<div class="form-group"><label class="form-label">产品名称</label><input class="form-input" id="productName" placeholder="产品名称"></div>' +
      '<div class="form-group"><label class="form-label">产品详细描述</label><textarea class="form-input" id="productDesc" rows="6" placeholder="完整产品描述，支持大段文字粘贴..."></textarea></div>' +
      '<div class="form-group"><label class="form-label">关键特点（逗号分隔）</label><input class="form-input" id="productFeatures" placeholder="特点1, 特点2, 特点3"></div>' +
      '<div class="form-group"><label class="form-label">价格区间</label><input class="form-input" id="productPrice" placeholder="例如: 10-50万"></div>' +
      '<button class="btn btn-primary" id="addProductBtn">添加到知识库</button></div>' +
      '<div class="card"><div class="card-title">厂家列表</div><div id="manufacturersList"><p style="color:var(--text-secondary)">请先选择行业</p></div></div>' +
      '<div class="card"><div class="card-title">添加厂家</div>' +
      '<div class="form-group"><label class="form-label">厂家名称</label><input class="form-input" id="mfrName" placeholder="厂家名称"></div>' +
      '<div class="form-group"><label class="form-label">厂家描述</label><textarea class="form-input" id="mfrDesc" rows="2" placeholder="简要描述..."></textarea></div>' +
      '<button class="btn btn-primary" id="addMfrBtn">添加厂家</button></div>' +
      '<div class="card"><div class="card-title">市场数据</div><div id="marketDataList"><p style="color:var(--text-secondary)">请先选择行业</p></div></div>' +
      '<div class="card"><div class="card-title">添加市场数据</div>' +
      '<div class="form-group"><label class="form-label">数据项名称</label><input class="form-input" id="marketKey" placeholder="例如: 市场规模"></div>' +
      '<div class="form-group"><label class="form-label">数据值</label><input class="form-input" id="marketValue" placeholder="例如: 500亿元"></div>' +
      '<button class="btn btn-primary" id="addMarketBtn">添加市场数据</button></div>' +
      '<div class="card"><div class="card-title">行业事实</div><div id="factsList"><p style="color:var(--text-secondary)">请先选择行业</p></div></div>' +
      '<div class="card"><div class="card-title">添加行业事实</div>' +
      '<div class="form-group"><label class="form-label">事实类别</label><input class="form-input" id="factCategory" placeholder="例如: 安全标准"></div>' +
      '<div class="form-group"><label class="form-label">事实内容</label><textarea class="form-input" id="factData" rows="2" placeholder="JSON格式或纯文本..."></textarea></div>' +
      '<button class="btn btn-primary" id="addFactBtn">添加事实</button></div>' +
      '<div class="card"><div class="card-title">数据管理</div>' +
      '<button class="btn btn-secondary" id="saveAllBtn" style="margin-right:8px">手动保存全部数据</button>' +
      '<button class="btn btn-secondary" id="restoreBackupBtn">从备份恢复</button></div>';
    document.getElementById('knowledgeIndustry').addEventListener('change', function(e) {
      var indId = e.target.value;
      if (!indId) return;
      loadKnowledgeData(indId);
    });
    document.getElementById('addProductBtn').addEventListener('click', function() {
      var indId = document.getElementById('knowledgeIndustry').value;
      if (!indId) { toast('请先选择行业', 'error'); return; }
      var desc = document.getElementById('productDesc').value.trim();
      var product = {
        name: document.getElementById('productName').value.trim(),
        description: desc,
        features: document.getElementById('productFeatures').value.split(',').map(function(s) { return s.trim(); }).filter(Boolean),
        price_range: document.getElementById('productPrice').value.trim()
      };
      if (!product.name) { toast('请输入产品名称', 'error'); return; }
      apiCall('/knowledge/add_product', { method: 'POST', body: JSON.stringify({ industry_id: indId, product: product }) }).then(function(res) {
        if (res.success) {
          toast('产品添加成功！', 'success');
          document.getElementById('productName').value = '';
          document.getElementById('productDesc').value = '';
          document.getElementById('productFeatures').value = '';
          document.getElementById('productPrice').value = '';
          loadKnowledgeData(indId);
        } else {
          toast('添加失败', 'error');
        }
      });
    });
    document.getElementById('addMfrBtn').addEventListener('click', function() {
      var indId = document.getElementById('knowledgeIndustry').value;
      if (!indId) { toast('请先选择行业', 'error'); return; }
      var mfr = { name: document.getElementById('mfrName').value.trim(), description: document.getElementById('mfrDesc').value.trim() };
      if (!mfr.name) { toast('请输入厂家名称', 'error'); return; }
      apiCall('/knowledge/add_manufacturer', { method: 'POST', body: JSON.stringify({ industry_id: indId, manufacturer: mfr }) }).then(function(res) {
        if (res.success) { toast('厂家添加成功！', 'success'); document.getElementById('mfrName').value = ''; document.getElementById('mfrDesc').value = ''; loadKnowledgeData(indId); }
        else { toast('添加失败', 'error'); }
      });
    });
    document.getElementById('addMarketBtn').addEventListener('click', function() {
      var indId = document.getElementById('knowledgeIndustry').value;
      if (!indId) { toast('请先选择行业', 'error'); return; }
      var key = document.getElementById('marketKey').value.trim();
      var val = document.getElementById('marketValue').value.trim();
      if (!key) { toast('请输入数据项名称', 'error'); return; }
      apiCall('/knowledge/add_market_data', { method: 'POST', body: JSON.stringify({ industry_id: indId, key: key, value: val }) }).then(function(res) {
        if (res.success) { toast('市场数据添加成功！', 'success'); document.getElementById('marketKey').value = ''; document.getElementById('marketValue').value = ''; loadKnowledgeData(indId); }
        else { toast('添加失败', 'error'); }
      });
    });
    document.getElementById('addFactBtn').addEventListener('click', function() {
      var indId = document.getElementById('knowledgeIndustry').value;
      if (!indId) { toast('请先选择行业', 'error'); return; }
      var cat = document.getElementById('factCategory').value.trim();
      var dataRaw = document.getElementById('factData').value.trim();
      if (!cat) { toast('请输入事实类别', 'error'); return; }
      var dataObj;
      try { dataObj = JSON.parse(dataRaw); } catch(e) { dataObj = { value: dataRaw }; }
      apiCall('/knowledge/add_fact', { method: 'POST', body: JSON.stringify({ industry_id: indId, category: cat, data: dataObj }) }).then(function(res) {
        if (res.success) { toast('事实添加成功！', 'success'); document.getElementById('factCategory').value = ''; document.getElementById('factData').value = ''; loadKnowledgeData(indId); }
        else { toast('添加失败', 'error'); }
      });
    });
    document.getElementById('saveAllBtn').addEventListener('click', function() {
      var indId = document.getElementById('knowledgeIndustry').value;
      if (!indId) { toast('请先选择行业', 'error'); return; }
      apiCall('/knowledge/' + indId + '/save_all', { method: 'POST' }).then(function(res) {
        if (res.success) { toast('全部数据已保存！', 'success'); } else { toast('保存失败', 'error'); }
      });
    });
    document.getElementById('restoreBackupBtn').addEventListener('click', function() {
      var indId = document.getElementById('knowledgeIndustry').value;
      if (!indId) { toast('请先选择行业', 'error'); return; }
      if (!confirm('确认从备份恢复？当前数据将被备份覆盖。')) return;
      apiCall('/knowledge/' + indId + '/restore_backup', { method: 'POST' }).then(function(res) {
        if (res.success) { toast('恢复成功！' + (res.message || ''), 'success'); loadKnowledgeData(indId); } else { toast('恢复失败: ' + (res.detail || ''), 'error'); }
      });
    });
  });
}

function loadKnowledgeData(indId) {
  apiCall('/knowledge/' + indId + '/products').then(function(res) {
    var el = document.getElementById('productsList');
    if (res.success && res.products && res.products.length > 0) {
      var html = '<table class="table"><thead><tr><th>名称</th><th>描述</th><th>价格</th><th>图片</th><th>操作</th></tr></thead><tbody>';
      for (var i = 0; i < res.products.length; i++) {
        var p = res.products[i];
        var name = p.name || p.model || '-';
        var desc = p.description || ((p.features || []).join(', '));
        if (desc.length > 80) desc = desc.substring(0, 80) + '...';
        var pJson = encodeURIComponent(JSON.stringify(p));
        var imgHtml = '';
        var images = p.images || [];
        var safeName = escapeAttr(name);
        var safeIndId = escapeAttr(indId);
        if (images.length > 0) {
          for (var j = 0; j < Math.min(images.length, 3); j++) {
            imgHtml += '<img src="' + escapeAttr(images[j].url) + '" class="prod-img-thumb" data-ind="' + safeIndId + '" data-pname="' + safeName + '" style="width:40px;height:40px;object-fit:cover;border-radius:4px;margin-right:2px;cursor:pointer" title="' + escapeAttr(images[j].description || '') + '">';
          }
          if (images.length > 3) imgHtml += '<span style="font-size:11px;color:var(--text-secondary)">+' + (images.length - 3) + '</span>';
        }
        html += '<tr><td>' + escapeHtml(name) + '</td><td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + escapeHtml(desc) + '</td><td>' + escapeHtml(p.price_range || p.price || '-') + '</td><td>' + imgHtml + '</td><td>' +
          '<button class="btn btn-secondary prod-img-btn" data-ind="' + safeIndId + '" data-pname="' + safeName + '" style="padding:2px 8px;font-size:12px;margin-right:4px">图片</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="editProduct(\'' + safeIndId + '\',decodeURIComponent(\'' + pJson + '\'))">编辑</button>' +
          '<button class="btn btn-secondary prod-del-btn" data-ind="' + safeIndId + '" data-pname="' + safeName + '" style="padding:2px 8px;font-size:12px;color:var(--danger)">删除</button></td></tr>';
      }
      html += '</tbody></table>';
      el.innerHTML = html;
      el.onclick = function(e) {
        var imgBtn = e.target.closest('.prod-img-btn') || e.target.closest('.prod-img-thumb');
        if (imgBtn) { showProductImages(imgBtn.getAttribute('data-ind'), imgBtn.getAttribute('data-pname')); return; }
        var delBtn = e.target.closest('.prod-del-btn');
        if (delBtn) { deleteProduct(delBtn.getAttribute('data-ind'), delBtn.getAttribute('data-pname')); return; }
      };
    } else {
      el.innerHTML = '<p style="color:var(--text-secondary)">暂无产品数据</p>';
    }
  });
  apiCall('/knowledge/' + indId + '/manufacturers').then(function(res) {
    var el = document.getElementById('manufacturersList');
    if (res.success && res.manufacturers && res.manufacturers.length > 0) {
      var html = '<table class="table"><thead><tr><th>名称</th><th>描述</th><th>操作</th></tr></thead><tbody>';
      for (var i = 0; i < res.manufacturers.length; i++) {
        var m = res.manufacturers[i];
        var mJson = encodeURIComponent(JSON.stringify(m));
        html += '<tr><td>' + escapeHtml(m.name || '-') + '</td><td>' + escapeHtml(m.description || '-') + '</td><td>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="editManufacturer(\'' + escapeAttr(indId) + '\',decodeURIComponent(\'' + mJson + '\'))">编辑</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;color:var(--danger)" onclick="deleteManufacturer(\'' + escapeAttr(indId) + '\',\'' + escapeAttr(m.name || '') + '\')">删除</button></td></tr>';
      }
      html += '</tbody></table>';
      el.innerHTML = html;
    } else {
      el.innerHTML = '<p style="color:var(--text-secondary)">暂无厂家数据</p>';
    }
  });
  apiCall('/knowledge/' + indId + '/market_data').then(function(res) {
    var el = document.getElementById('marketDataList');
    if (res.success && res.market_data && Object.keys(res.market_data).length > 0) {
      var html = '<table class="table"><thead><tr><th>数据项</th><th>值</th><th>操作</th></tr></thead><tbody>';
      for (var k in res.market_data) {
        if (k === '_updated_at') continue;
        var val = res.market_data[k];
        var valStr = typeof val === 'object' ? JSON.stringify(val) : String(val);
        var valEnc = encodeURIComponent(valStr);
        html += '<tr><td>' + escapeHtml(k) + '</td><td>' + escapeHtml(valStr) + '</td><td>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="editMarketData(\'' + escapeAttr(indId) + '\',\'' + escapeAttr(k) + '\',decodeURIComponent(\'' + valEnc + '\'))">编辑</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;color:var(--danger)" onclick="deleteMarketData(\'' + escapeAttr(indId) + '\',\'' + escapeAttr(k) + '\')">删除</button></td></tr>';
      }
      html += '</tbody></table>';
      el.innerHTML = html;
    } else {
      el.innerHTML = '<p style="color:var(--text-secondary)">暂无市场数据</p>';
    }
  });
  apiCall('/knowledge/' + indId + '/facts').then(function(res) {
    var el = document.getElementById('factsList');
    if (res.success && res.facts && Object.keys(res.facts).length > 0) {
      var html = '<table class="table"><thead><tr><th>类别</th><th>内容</th><th>操作</th></tr></thead><tbody>';
      for (var k in res.facts) {
        if (k === '_updated_at') continue;
        var val = typeof res.facts[k] === 'object' ? JSON.stringify(res.facts[k], null, 2) : res.facts[k];
        var fJson = encodeURIComponent(JSON.stringify(res.facts[k]));
        html += '<tr><td>' + escapeHtml(k) + '</td><td style="max-width:300px;overflow:hidden;text-overflow:ellipsis">' + escapeHtml(val) + '</td><td>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="editFact(\'' + escapeAttr(indId) + '\',\'' + escapeAttr(k) + '\',decodeURIComponent(\'' + fJson + '\'))">编辑</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;color:var(--danger)" onclick="deleteFact(\'' + escapeAttr(indId) + '\',\'' + escapeAttr(k) + '\')">删除</button></td></tr>';
      }
      html += '</tbody></table>';
      el.innerHTML = html;
    } else {
      el.innerHTML = '<p style="color:var(--text-secondary)">暂无事实数据</p>';
    }
  });
}

function showModal(title, bodyHtml, onSave) {
  var overlay = document.createElement('div');
  overlay.id = 'editModal';
  overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:9999;display:flex;align-items:center;justify-content:center';
  var box = document.createElement('div');
  box.style.cssText = 'background:var(--bg-card);border-radius:8px;padding:24px;width:90%;max-width:600px;max-height:80vh;overflow-y:auto;box-shadow:0 4px 24px rgba(0,0,0,0.3)';
  box.innerHTML = '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px"><h3 style="margin:0">' + title + '</h3><button onclick="closeModal()" style="background:none;border:none;font-size:20px;cursor:pointer;color:var(--text-secondary)">&times;</button></div>' +
    '<div id="modalBody">' + bodyHtml + '</div>' +
    '<div style="display:flex;gap:8px;margin-top:16px;justify-content:flex-end"><button class="btn btn-secondary" onclick="closeModal()">取消</button><button class="btn btn-primary" id="modalSaveBtn">保存</button></div>';
  overlay.appendChild(box);
  document.body.appendChild(overlay);
  document.getElementById('modalSaveBtn').addEventListener('click', onSave);
}

function closeModal() {
  var m = document.getElementById('editModal');
  if (m) m.remove();
}

// 页面内 HTML 排版预览（modal + iframe srcdoc，替代 window.open + document.write，避免被浏览器拦截）
function showHtmlPreview(html) {
  closeHtmlPreview();
  var overlay = document.createElement('div');
  overlay.id = 'htmlPreviewModal';
  overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:9999;display:flex;align-items:center;justify-content:center';
  var box = document.createElement('div');
  box.style.cssText = 'background:#fff;border-radius:8px;width:440px;max-width:95%;height:85vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.3)';
  var header = document.createElement('div');
  header.style.cssText = 'display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border)';
  var title = document.createElement('h3');
  title.style.cssText = 'margin:0;font-size:15px';
  title.textContent = '排版预览';
  var closeBtn = document.createElement('button');
  closeBtn.textContent = '×';
  closeBtn.style.cssText = 'background:none;border:none;font-size:20px;cursor:pointer;color:var(--text-secondary)';
  closeBtn.onclick = closeHtmlPreview;
  header.appendChild(title);
  header.appendChild(closeBtn);
  var iframe = document.createElement('iframe');
  iframe.style.cssText = 'flex:1;border:none;width:100%';
  iframe.setAttribute('sandbox', '');
  box.appendChild(header);
  box.appendChild(iframe);
  overlay.appendChild(box);
  overlay.addEventListener('click', function(e) { if (e.target === overlay) closeHtmlPreview(); });
  document.body.appendChild(overlay);
  iframe.srcdoc = html;
}

function closeHtmlPreview() {
  var m = document.getElementById('htmlPreviewModal');
  if (m) m.remove();
}

function showProductImages(indId, productName) {
  apiCall('/knowledge/' + indId + '/products/' + encodeURIComponent(productName) + '/images').then(function(res) {
    if (!res.success) { toast('获取图片失败', 'error'); return; }
    var images = res.images || [];
    var typeLabels = {product_main: '产品主图', product_detail: '细节图', certificate: '证书图', scene: '场景图'};
    var imgListHtml = '';
    for (var i = 0; i < images.length; i++) {
      var img = images[i];
      var safeImgUrl = escapeAttr(img.url);
      imgListHtml += '<div style="display:inline-block;margin:8px;text-align:center;vertical-align:top">' +
        '<img src="' + escapeAttr(img.url) + '" style="width:120px;height:90px;object-fit:cover;border-radius:6px;border:1px solid var(--border)"><br>' +
        '<span style="font-size:11px;color:var(--text-secondary)">' + escapeHtml(typeLabels[img.type] || img.type) + '</span><br>' +
        '<span style="font-size:11px;max-width:120px;display:inline-block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + escapeHtml(img.description || '') + '</span><br>' +
        '<button class="btn btn-secondary img-del-btn" data-ind="' + escapeAttr(indId) + '" data-pname="' + escapeAttr(productName) + '" data-imgurl="' + safeImgUrl + '" style="padding:1px 6px;font-size:10px;color:var(--danger);margin-top:4px">删除</button>' +
        '</div>';
    }
    if (images.length === 0) {
      imgListHtml = '<p style="color:var(--text-secondary);margin:12px 0">暂无图片，点击下方上传</p>';
    }
    var body = '<div id="imgUploadCtx" data-ind="' + escapeAttr(indId) + '" data-pname="' + escapeAttr(productName) + '" style="display:none"></div>' +
      '<div id="productImageList" style="margin-bottom:16px">' + imgListHtml + '</div>' +
      '<div style="border-top:1px solid var(--border);padding-top:16px">' +
      '<h4 style="margin:0 0 12px">上传新图片</h4>' +
      '<div class="form-group"><label class="form-label">图片类型</label><select class="form-input" id="imgUploadType">' +
      '<option value="product_main">产品主图</option><option value="product_detail">细节图</option>' +
      '<option value="certificate">证书图</option><option value="scene">场景图</option></select></div>' +
      '<div class="form-group"><label class="form-label">图片描述</label><input class="form-input" id="imgUploadDesc" placeholder="例如：东风天龙KL整车正面照"></div>' +
      '<div id="imgDropZone" style="border:2px dashed var(--border);border-radius:8px;padding:24px;text-align:center;cursor:pointer;transition:border-color 0.2s" ' +
      'onclick="document.getElementById(\'imgFileInput\').click()" ' +
      'ondragover="event.preventDefault();this.style.borderColor=\'var(--primary)\'" ' +
      'ondragleave="this.style.borderColor=\'var(--border)\'" ' +
      'ondrop="event.preventDefault();this.style.borderColor=\'var(--border)\';_imgDropHandler(event)">' +
      '<div id="imgPreviewArea"></div>' +
      '<p id="imgDropHint" style="margin:0;color:var(--text-secondary)">点击选择图片 或 拖拽到此处</p>' +
      '<p style="margin:4px 0 0;font-size:12px;color:var(--text-secondary)">支持 jpg/png，单文件最大5MB</p>' +
      '</div>' +
      '<input type="file" id="imgFileInput" accept="image/jpeg,image/png,image/jpg" style="display:none" onchange="_imgFileChangeHandler(this.files)">' +
      '<div id="imgUploadStatus" style="margin-top:8px"></div>' +
      '</div>';
    showModal('产品图片 - ' + escapeHtml(productName), body, function() {
      _doImageUpload(indId, productName);
    });
    var saveBtn = document.getElementById('modalSaveBtn');
    if (saveBtn) { saveBtn.id = 'modalImgSaveBtn'; }
    document.getElementById('productImageList').addEventListener('click', function(e) {
      var btn = e.target.closest('.img-del-btn');
      if (!btn) return;
      var dInd = btn.getAttribute('data-ind');
      var dPname = btn.getAttribute('data-pname');
      var dUrl = btn.getAttribute('data-imgurl');
      deleteProductImage(dInd, dPname, dUrl);
    });
  });
}

var _pendingImageFile = null;
var _pendingImagePreviewUrl = null;

function _imgCtx() {
  var el = document.getElementById('imgUploadCtx');
  if (!el) return null;
  return { indId: el.getAttribute('data-ind'), productName: el.getAttribute('data-pname') };
}

function _imgDropHandler(event) {
  event.dataTransfer.dropEffect = 'copy';
  _previewSelectedFile(event.dataTransfer.files);
}

function _imgFileChangeHandler(files) {
  _previewSelectedFile(files);
}

function _previewSelectedFile(files) {
  if (!files || files.length === 0) return;
  var file = files[0];
  if (file.size > 5 * 1024 * 1024) { toast('文件超过5MB限制', 'error'); return; }
  if (!['image/jpeg', 'image/png', 'image/jpg'].includes(file.type)) { toast('仅支持jpg/png格式', 'error'); return; }
  _pendingImageFile = file;
  if (_pendingImagePreviewUrl) { URL.revokeObjectURL(_pendingImagePreviewUrl); }
  _pendingImagePreviewUrl = URL.createObjectURL(file);
  var preview = document.getElementById('imgPreviewArea');
  var hint = document.getElementById('imgDropHint');
  if (preview) {
    preview.innerHTML = '<img src="' + _pendingImagePreviewUrl + '" style="max-width:100%;max-height:180px;border-radius:6px;margin-bottom:8px"><br><span style="font-size:12px;color:var(--primary)">' + escapeHtml(file.name) + ' (' + (file.size / 1024).toFixed(1) + 'KB) - 点击"保存"上传</span>';
  }
  if (hint) hint.style.display = 'none';
  var saveBtn = document.getElementById('modalImgSaveBtn');
  if (saveBtn) { saveBtn.style.fontWeight = 'bold'; }
}

function _doImageUpload(indId, productName) {
  if (!_pendingImageFile) { closeModal(); return; }
  var file = _pendingImageFile;
  var imgType = document.getElementById('imgUploadType') ? document.getElementById('imgUploadType').value : 'product_main';
  var imgDesc = document.getElementById('imgUploadDesc') ? document.getElementById('imgUploadDesc').value.trim() : '';
  var formData = new FormData();
  formData.append('file', file);
  formData.append('image_type', imgType);
  formData.append('description', imgDesc || file.name);
  var saveBtn = document.getElementById('modalImgSaveBtn');
  if (saveBtn) { saveBtn.disabled = true; saveBtn.textContent = '上传中...'; }
  fetch('/knowledge/' + indId + '/products/' + encodeURIComponent(productName) + '/upload-image', {
    method: 'POST', body: formData, credentials: 'same-origin'
  }).then(function(r) { return r.json(); }).then(function(res) {
    if (res.success) {
      toast('图片上传成功！', 'success');
      _pendingImageFile = null;
      if (_pendingImagePreviewUrl) { URL.revokeObjectURL(_pendingImagePreviewUrl); _pendingImagePreviewUrl = null; }
      closeModal();
      showProductImages(indId, productName);
    } else {
      toast('上传失败: ' + (res.detail || ''), 'error');
      if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = '保存'; }
    }
  }).catch(function(e) {
    toast('上传失败', 'error');
    if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = '保存'; }
  });
}

function handleImageDrop(event, indId, productName) {
  var files = event.dataTransfer.files;
  handleImageUpload(files, indId, productName);
}

function deleteProductImage(indId, productName, imageUrl) {
  if (!confirm('确认删除该图片？')) return;
  fetch('/knowledge/' + indId + '/products/' + encodeURIComponent(productName) + '/images?image_url=' + encodeURIComponent(imageUrl), {
    method: 'DELETE', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin'
  }).then(function(r) { return r.json(); }).then(function(res) {
    if (res.success) { toast('图片已删除', 'success'); showProductImages(indId, productName); }
    else { toast('删除失败', 'error'); }
  }).catch(function() { toast('删除失败', 'error'); });
}

function editProduct(indId, productJson) {
  var p;
  try { p = JSON.parse(productJson); } catch(e) { p = {}; }
  var features = (p.features || p.application_scenario || []);
  var featStr = Array.isArray(features) ? features.join(', ') : (features || '');
  var body = '<div class="form-group"><label class="form-label">产品名称</label><input class="form-input" id="editProductName" value="' + escapeAttr(p.name || p.model || '') + '"></div>' +
    '<div class="form-group"><label class="form-label">产品详细描述</label><textarea class="form-input" id="editProductDesc" rows="4">' + escapeHtml(p.description || '') + '</textarea></div>' +
    '<div class="form-group"><label class="form-label">关键特点（逗号分隔）</label><input class="form-input" id="editProductFeatures" value="' + escapeAttr(featStr) + '"></div>' +
    '<div class="form-group"><label class="form-label">价格区间</label><input class="form-input" id="editProductPrice" value="' + escapeAttr(p.price_range || p.price || '') + '"></div>';
  showModal('编辑产品', body, function() {
    var updated = {
      name: document.getElementById('editProductName').value.trim(),
      description: document.getElementById('editProductDesc').value.trim(),
      features: document.getElementById('editProductFeatures').value.split(',').map(function(s) { return s.trim(); }).filter(Boolean),
      price_range: document.getElementById('editProductPrice').value.trim()
    };
    if (!updated.name) { toast('名称不能为空', 'error'); return; }
    apiCall('/knowledge/add_product', { method: 'POST', body: JSON.stringify({ industry_id: indId, product: updated }) }).then(function(res) {
      if (res.success) { toast('产品更新成功！', 'success'); closeModal(); loadKnowledgeData(indId); }
      else { toast('更新失败', 'error'); }
    });
  });
}

function editManufacturer(indId, mfrJson) {
  var m;
  try { m = JSON.parse(mfrJson); } catch(e) { m = {}; }
  var body = '<div class="form-group"><label class="form-label">厂家名称</label><input class="form-input" id="editMfrName" value="' + escapeAttr(m.name || '') + '"></div>' +
    '<div class="form-group"><label class="form-label">厂家描述</label><textarea class="form-input" id="editMfrDesc" rows="4">' + escapeHtml(m.description || '') + '</textarea></div>';
  showModal('编辑厂家', body, function() {
    var updated = {
      name: document.getElementById('editMfrName').value.trim(),
      description: document.getElementById('editMfrDesc').value.trim()
    };
    if (!updated.name) { toast('名称不能为空', 'error'); return; }
    apiCall('/knowledge/add_manufacturer', { method: 'POST', body: JSON.stringify({ industry_id: indId, manufacturer: updated }) }).then(function(res) {
      if (res.success) { toast('厂家更新成功！', 'success'); closeModal(); loadKnowledgeData(indId); }
      else { toast('更新失败', 'error'); }
    });
  });
}

function editMarketData(indId, key, val) {
  var body = '<div class="form-group"><label class="form-label">数据项名称</label><input class="form-input" id="editMarketKey" value="' + escapeAttr(key) + '"></div>' +
    '<div class="form-group"><label class="form-label">数据值</label><input class="form-input" id="editMarketValue" value="' + escapeAttr(String(val)) + '"></div>';
  showModal('编辑市场数据', body, function() {
    var newKey = document.getElementById('editMarketKey').value.trim();
    var newVal = document.getElementById('editMarketValue').value.trim();
    if (!newKey) { toast('名称不能为空', 'error'); return; }
    if (newKey !== key) { apiCall('/knowledge/delete_market_data', { method: 'POST', body: JSON.stringify({ industry_id: indId, name: key }) }); }
    apiCall('/knowledge/add_market_data', { method: 'POST', body: JSON.stringify({ industry_id: indId, key: newKey, value: newVal }) }).then(function(res) {
      if (res.success) { toast('市场数据更新成功！', 'success'); closeModal(); loadKnowledgeData(indId); }
      else { toast('更新失败', 'error'); }
    });
  });
}

function editFact(indId, category, factJson) {
  var f;
  try { f = JSON.parse(factJson); } catch(e) { f = { value: factJson }; }
  var factStr = typeof f === 'object' ? JSON.stringify(f, null, 2) : String(f);
  var body = '<div class="form-group"><label class="form-label">事实类别</label><input class="form-input" id="editFactCategory" value="' + escapeAttr(category) + '"></div>' +
    '<div class="form-group"><label class="form-label">事实内容</label><textarea class="form-input" id="editFactData" rows="4">' + escapeHtml(factStr) + '</textarea></div>';
  showModal('编辑行业事实', body, function() {
    var newCat = document.getElementById('editFactCategory').value.trim();
    var dataRaw = document.getElementById('editFactData').value.trim();
    if (!newCat) { toast('类别不能为空', 'error'); return; }
    var dataObj;
    try { dataObj = JSON.parse(dataRaw); } catch(e) { dataObj = { value: dataRaw }; }
    if (newCat !== category) { apiCall('/knowledge/delete_fact', { method: 'POST', body: JSON.stringify({ industry_id: indId, name: category }) }); }
    apiCall('/knowledge/add_fact', { method: 'POST', body: JSON.stringify({ industry_id: indId, category: newCat, data: dataObj }) }).then(function(res) {
      if (res.success) { toast('事实更新成功！', 'success'); closeModal(); loadKnowledgeData(indId); }
      else { toast('更新失败', 'error'); }
    });
  });
}

function deleteProduct(indId, name) {
  if (!confirm('确认删除产品: ' + name + '?')) return;
  apiCall('/knowledge/delete_product', { method: 'POST', body: JSON.stringify({ industry_id: indId, name: name }) }).then(function(res) {
    if (res.success) { toast('已删除', 'success'); loadKnowledgeData(indId); } else { toast('删除失败', 'error'); }
  });
}

function deleteManufacturer(indId, name) {
  if (!confirm('确认删除厂家: ' + name + '?')) return;
  apiCall('/knowledge/delete_manufacturer', { method: 'POST', body: JSON.stringify({ industry_id: indId, name: name }) }).then(function(res) {
    if (res.success) { toast('已删除', 'success'); loadKnowledgeData(indId); } else { toast('删除失败', 'error'); }
  });
}

function deleteMarketData(indId, name) {
  if (!confirm('确认删除市场数据: ' + name + '?')) return;
  apiCall('/knowledge/delete_market_data', { method: 'POST', body: JSON.stringify({ industry_id: indId, name: name }) }).then(function(res) {
    if (res.success) { toast('已删除', 'success'); loadKnowledgeData(indId); } else { toast('删除失败', 'error'); }
  });
}

function deleteFact(indId, name) {
  if (!confirm('确认删除事实: ' + name + '?')) return;
  apiCall('/knowledge/delete_fact', { method: 'POST', body: JSON.stringify({ industry_id: indId, name: name }) }).then(function(res) {
    if (res.success) { toast('已删除', 'success'); loadKnowledgeData(indId); } else { toast('删除失败', 'error'); }
  });
}

function renderContent(area) {
  apiCall('/industries').then(function(data) {
    var registry = data.registry || [];
    var industries = registry.map(function(i) { return { id: i.id, name: i.name }; });
    var opts = '';
    for (var i = 0; i < industries.length; i++) {
      opts += '<option value="' + escapeAttr(industries[i].id) + '">' + escapeHtml(industries[i].name) + '</option>';
    }
    area.innerHTML = '<div class="card"><div class="card-title">AI 内容生成</div>' +
      '<div class="form-group"><label class="form-label">行业</label><select class="form-input" id="contentIndustry"><option value="">-- 请选择 --</option>' + opts + '</select></div>' +
      '<div class="form-group"><label class="form-label">目标关键词</label><input class="form-input" id="contentKeyword" placeholder="例如: 油罐车选购指南"></div>' +
      '<div class="form-group"><label class="form-label">发布平台</label><select class="form-input" id="contentPlatform"><option value="baijiahao">百家号</option><option value="zhihu">知乎</option><option value="toutiao">头条</option><option value="sohu">搜狐</option></select></div>' +
      '<div class="form-group"><label class="form-label">内容类型</label><select class="form-input" id="contentType"><option value="product_guide">产品指南</option><option value="industry_analysis">行业分析</option><option value="case_study">案例研究</option><option value="faq">FAQ</option><option value="buying_guide">选购攻略</option><option value="comparison">产品对比</option></select></div>' +
      '<button class="btn btn-primary" id="generateBtn">开始 AI 生成</button></div>' +
      '<div class="card" id="generateResult" style="display:none"><div class="card-title">生成结果</div><div id="resultContent"></div></div>';
    document.getElementById('generateBtn').addEventListener('click', function() {
      var industryId = document.getElementById('contentIndustry').value;
      var keyword = document.getElementById('contentKeyword').value.trim();
      var platform = document.getElementById('contentPlatform').value;
      var contentType = document.getElementById('contentType').value;
      if (!industryId) { toast('请选择行业', 'error'); return; }
      if (!keyword) { toast('请输入关键词', 'error'); return; }
      toast('AI 正在生成内容，通常需要1-3分钟，请耐心等待...', 'info');
      var btn = document.getElementById('generateBtn');
      btn.disabled = true;
      btn.textContent = '生成中(0s)...';
      var genStart = Date.now();
      var genTimer = setInterval(function() {
        var sec = Math.round((Date.now() - genStart) / 1000);
        btn.textContent = '生成中(' + sec + 's)...';
      }, 1000);
      var ctrl = new AbortController();
      var timeout = setTimeout(function() { ctrl.abort(); }, 180000);
      fetch(API + '/content/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ industry_id: industryId, keyword: keyword, platform: platform, content_type: contentType }),
        signal: ctrl.signal
      }).then(function(r) {
        clearTimeout(timeout);
        if (!r.ok) return { success: false, detail: 'HTTP ' + r.status };
        return r.json();
      }).then(function(res) {
        clearInterval(genTimer);
        btn.disabled = false;
        btn.textContent = '开始 AI 生成';
        var resultEl = document.getElementById('generateResult');
        var contentEl = document.getElementById('resultContent');
        resultEl.style.display = 'block';
        if (res && res.success) {
          var evalData = res.evaluation || {};
          var score = (evalData.total || 0).toFixed(2);
          var grade = evalData.grade || 'N/A';
          var scoreColor = (evalData.total || 0) >= 0.85 ? 'var(--success)' : 'var(--warning)';
          var html = '<div class="stats-grid" style="margin-bottom:16px">' +
            '<div class="stat-card"><div class="stat-value" style="color:' + scoreColor + '">' + score + '</div><div class="stat-label">E-E-A-T 评分</div></div>' +
            '<div class="stat-card"><div class="stat-value">' + grade + '</div><div class="stat-label">等级</div></div>' +
            '<div class="stat-card"><div class="stat-value">' + (res.attempts || 1) + '</div><div class="stat-label">生成次数</div></div>' +
            '</div>' +
            '<h4 style="margin:12px 0 8px">' + escapeHtml(res.content ? (res.content.title || '无标题') : '无标题') + '</h4>' +
            '<div class="content-body" id="contentBody" style="max-height:400px;overflow-y:auto;border:1px solid var(--border);padding:16px;border-radius:6px;line-height:1.8"></div>' +
            '<div style="margin-top:12px;display:flex;gap:8px">' +
            '<button class="btn btn-primary" id="previewHtmlBtn" style="flex:1">📄 预览排版效果</button>' +
            '<button class="btn btn-secondary" id="copyHtmlBtn" style="flex:1">📋 复制HTML代码</button>' +
            '</div>';
          contentEl.innerHTML = html;
          var bodyEl = document.getElementById('contentBody');
          var bodyText = res.content ? (res.content.content || res.content.body || res.content.full_text || '') : '';
          bodyEl.textContent = bodyText;
          var contentId = res.content_id || '';
          var previewBtn = document.getElementById('previewHtmlBtn');
          if (previewBtn) {
            previewBtn.onclick = function() {
              if (!contentId) { toast('内容ID缺失', 'error'); return; }
              toast('正在生成HTML预览...', 'info');
              fetch('/content/' + contentId + '/html?theme=wechat', { credentials: 'same-origin' }).then(function(r) { return r.json(); }).then(function(data) {
                if (data && data.html) {
                  showHtmlPreview(data.html);
                } else {
                  toast('HTML生成失败', 'error');
                }
              }).catch(function() { toast('HTML预览失败', 'error'); });
            };
          }
          var copyBtn = document.getElementById('copyHtmlBtn');
          if (copyBtn) {
            copyBtn.onclick = function() {
              if (!contentId) { toast('内容ID缺失', 'error'); return; }
              fetch('/content/' + contentId + '/html?theme=wechat', { credentials: 'same-origin' }).then(function(r) { return r.json(); }).then(function(data) {
                if (data && data.html) {
                  navigator.clipboard.writeText(data.html).then(function() {
                    toast('HTML代码已复制到剪贴板', 'success');
                  }).catch(function() {
                    toast('复制失败', 'error');
                  });
                }
              }).catch(function() { toast('获取HTML失败', 'error'); });
            };
          }
        } else {
          var msg = (res && res.detail) ? res.detail : '生成失败，请检查 API 配置';
          contentEl.innerHTML = '<p style="color:var(--danger)">' + escapeHtml(msg) + '</p>';
        }
      });
    });
  });
}

function renderPublish(area) {
  apiCall('/contents').then(function(contentsRes) {
    var contents = contentsRes.contents || [];
    // 加载客户/类目矩阵用于「类目账号」下拉；接口未就绪时静默降级为默认账号（兼容旧行为）
    apiCall('/accounts/matrix').then(function(matrixRes) {
      var clients = (matrixRes && matrixRes.success && matrixRes.matrix) ? matrixRes.matrix : [];
      _accountClientsCache = {};
      var ci;
      for (ci = 0; ci < clients.length; ci++) { _accountClientsCache[clients[ci].id] = clients[ci].name || clients[ci].id; }
      var clientOpts = '<option value="">默认账号（旧行为）</option>';
      for (ci = 0; ci < clients.length; ci++) {
        clientOpts += '<option value="' + escapeAttr(clients[ci].id) + '">' + escapeHtml(clients[ci].name || clients[ci].id) + '</option>';
      }
    var itemsHtml = '';
    for (var i = 0; i < contents.length; i++) {
      var c = contents[i];
      itemsHtml += '<div class="publish-item" data-id="' + escapeAttr(c.id) + '">' +
        '<div><strong>' + escapeHtml(c.title) + '</strong><span class="tag tag-blue" style="margin-left:8px">' + escapeHtml(c.industry_id) + '</span>' +
        '<span class="tag tag-green" style="margin-left:4px">' + escapeHtml(c.grade || 'N/A') + '</span></div>' +
        '<div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">' +
        '<label><input type="checkbox" class="plat-check" value="baijiahao" checked> 百家号</label>' +
        '<label><input type="checkbox" class="plat-check" value="sohu"> 搜狐</label>' +
        '<label><input type="checkbox" class="plat-check" value="cnblogs"> 博客园</label>' +
        '<label><input type="checkbox" class="plat-check" value="csdn"> CSDN</label>' +
        '<label><input type="checkbox" class="plat-check" value="zhihu"> 知乎</label>' +
        '<label><input type="checkbox" class="plat-check" value="toutiao"> 头条</label>' +
        '<label style="font-size:13px;color:var(--text-secondary)">类目账号 <select class="form-input client-select" style="padding:2px 6px;font-size:12px;width:auto">' + clientOpts + '</select></label>' +
        '<button class="btn btn-secondary" style="padding:2px 10px;font-size:12px;margin-left:auto;color:var(--danger)" onclick="deleteContent(\'' + escapeAttr(c.id) + '\')">删除</button></div></div>';
    }
    area.innerHTML = '<div class="card"><div class="card-title">选择要发布的内容</div>' +
      '<div id="publishContents">' + (contents.length === 0 ? '<p style="color:var(--text-secondary)">暂无内容，请先在「内容生成」中创建</p>' : itemsHtml) + '</div>' +
      '<button class="btn btn-primary" id="publishBtn" style="margin-top:16px"' + (contents.length === 0 ? ' disabled' : '') + '>发布选中内容</button></div>' +
      '<div class="card"><div class="card-title">发布记录</div><div id="publishRecords"><p style="color:var(--text-secondary)">加载中...</p></div></div>';
    var publishBtn = document.getElementById('publishBtn');
    if (publishBtn) {
      publishBtn.addEventListener('click', function() {
        var items = document.querySelectorAll('.publish-item');
        if (items.length === 0) { toast('无内容可发布', 'error'); return; }
        var successCount = 0;
        var failCount = 0;
        var promises = [];
        for (var i = 0; i < items.length; i++) {
          (function(item) {
            var contentId = item.dataset.id;
            var checkboxes = item.querySelectorAll('.plat-check:checked');
            if (checkboxes.length === 0) return;
            var platforms = [];
            for (var j = 0; j < checkboxes.length; j++) { platforms.push(checkboxes[j].value); }
            var clientSel = item.querySelector('.client-select');
            var clientId = clientSel && clientSel.value ? clientSel.value : null;
            promises.push(apiCall('/publish/execute', { method: 'POST', body: JSON.stringify({ content_id: contentId, platforms: platforms, client_id: clientId }) }).then(function(res) {
              if (res.success) { successCount++; } else { failCount++; }
            }));
          })(items[i]);
        }
        if (promises.length === 0) {
          toast('请至少为一个内容选择发布平台', 'error');
          return;
        }
        publishBtn.disabled = true;
        publishBtn.textContent = '发布中...';
        toast('正在发布，请耐心等待（可能需要1-2分钟）...', 'info');
        Promise.all(promises).then(function() {
          publishBtn.disabled = false;
          publishBtn.textContent = '发布选中内容';
          if (successCount > 0) {
            toast('发布完成！成功 ' + successCount + ' 条' + (failCount > 0 ? '，失败 ' + failCount + ' 条' : ''), successCount > 0 && failCount === 0 ? 'success' : 'warning');
          } else if (failCount > 0) {
            toast('发布失败 ' + failCount + ' 条', 'error');
          }
          loadPublishRecords();
        }).catch(function(e) {
          publishBtn.disabled = false;
          publishBtn.textContent = '发布选中内容';
          toast('发布异常: ' + (e.message || e), 'error');
        });
      });
    }
    loadPublishRecords();
    });
  });
}

function loadPublishRecords() {
  var el = document.getElementById('publishRecords');
  if (!el) return;
  apiCall('/publish/records').then(function(res) {
    if (!res.success || !res.records || res.total === 0) {
      el.innerHTML = '<p style="color:var(--text-secondary)">暂无发布记录</p>';
      return;
    }
    var html = '<div style="display:flex;justify-content:flex-end;margin-bottom:10px">' +
      '<button class="btn btn-secondary" onclick="clearFailedRecords()" style="font-size:13px;padding:6px 12px">清空失败记录</button></div>' +
      '<table class="table"><thead><tr><th>标题</th><th>类目</th><th>平台</th><th>状态</th><th>时间</th><th>操作</th></tr></thead><tbody>';
    // 最新记录显示在最上面；idx 为原始数组下标（删除接口按原始下标定位）
    for (var i = res.records.length - 1; i >= 0; i--) {
      var r = res.records[i];
      var statusTag = r.status === 'published' ? '<span class="tag tag-green">已发布</span>' :
                      r.status === 'draft' ? '<span class="tag tag-yellow">草稿</span>' :
                      r.status === 'failed' ? '<span class="tag tag-red">失败</span>' :
                      r.status === 'login_required' ? '<span class="tag tag-red">需登录</span>' :
                      '<span class="tag tag-blue">处理中</span>';
      var errorMsg = (r.status === 'failed' || r.status === 'login_required') && (r.error || r.message) ? ' <small style="color:var(--text-secondary)">(' + escapeHtml(r.error || r.message) + ')</small>' : '';
      var clientName = r.client_id ? (_accountClientsCache[r.client_id] || r.client_id) : '默认';
      html += '<tr><td>' + escapeHtml(r.title || '-') + '</td><td>' + escapeHtml(clientName) + '</td><td>' + escapeHtml(r.platform) + '</td><td>' + statusTag + errorMsg + '</td><td>' + escapeHtml(r.time) + '</td>' +
              '<td><button class="btn btn-secondary" onclick="deletePublishRecord(' + i + ')" style="font-size:12px;padding:4px 10px">删除</button></td></tr>';
    }
      html += '</tbody></table>';
      el.innerHTML = html;
  });
}

function deletePublishRecord(index) {
  if (!confirm('确认删除这条发布记录？')) return;
  fetch('/publish/records/' + index, { method: 'DELETE', credentials: 'same-origin' }).then(function(r) { return r.json(); }).then(function(res) {
    if (res.success) { toast('记录已删除', 'success'); loadPublishRecords(); }
    else { toast('删除失败: ' + (res.detail || ''), 'error'); }
  }).catch(function() { toast('删除失败', 'error'); });
}

function clearFailedRecords() {
  if (!confirm('确认清空所有「失败/需登录」的发布记录？已发布和草稿记录会保留。')) return;
  fetch('/publish/records/clear_failed', { method: 'POST', credentials: 'same-origin' }).then(function(r) { return r.json(); }).then(function(res) {
    if (res.success) { toast('已清空 ' + res.removed + ' 条失败记录', 'success'); loadPublishRecords(); }
    else { toast('清空失败: ' + (res.detail || ''), 'error'); }
  }).catch(function() { toast('清空失败', 'error'); });
}

function deleteContent(contentId) {
  if (!confirm('确认删除该内容？删除后不可恢复。')) return;
  fetch('/content/' + contentId, { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin' }).then(function(r) { return r.json(); }).then(function(res) {
    if (res.success) { toast('内容已删除', 'success'); renderPublish(document.getElementById('contentArea')); }
    else { toast('删除失败: ' + (res.detail || ''), 'error'); }
  }).catch(function() { toast('删除失败', 'error'); });
}

var _monitorTrendChart = null;
var _monitorPlatformNames = { deepseek: 'DeepSeek', doubao: '豆包', wenxin: '文心一言', qianwen: '千问', kimi: 'Kimi', xunfei: '讯飞星火', kua_ke: '夸克AI', baidu_ai: '百度AI', douyin_ai: '抖音AI', nami_ai: '纳米AI', yuanbao: '腾讯元宝' };
var _monitorQualityLabels = { direct: '直接推荐', reference: '参考引用', implicit: '间接提及' };
var _monitorQualityClass = { direct: 'quality-direct', reference: 'quality-reference', implicit: 'quality-implicit' };

function renderMonitor(area) {
  area.innerHTML =
    '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">' +
      '<div></div>' +
      '<div style="display:flex;gap:8px">' +
        '<button class="btn btn-primary" id="monCreateTaskBtn">+ 新建监测任务</button>' +
        '<button class="btn btn-secondary" id="monRefreshBtn">刷新数据</button>' +
      '</div>' +
    '</div>' +
    '<div style="display:flex;gap:6px;margin-bottom:16px;flex-wrap:wrap">' +
      '<button class="btn btn-sm btn-primary" onclick="renderMonitor(document.getElementById(\'contentArea\'))">📊 总览</button>' +
      '<button class="btn btn-sm btn-secondary" onclick="window.location.href=\'/monitor/distillation\'">💧 蒸馏词</button>' +
      '<button class="btn btn-sm btn-secondary" onclick="window.location.href=\'/monitor/exposure\'">📞 曝光统计</button>' +
      '<button class="btn btn-sm btn-secondary" onclick="window.location.href=\'/monitor/sentiment\'">😊 舆情分析</button>' +
      '<button class="btn btn-sm btn-secondary" onclick="window.location.href=\'/monitor/rankings\'">🏆 TOP排名</button>' +
    '</div>' +
    '<div class="stats-grid">' +
      '<div class="stat-card"><div class="stat-value" id="monTodayMentions">0</div><div class="stat-label">今日收录总量</div><div id="monMentionsChange" style="font-size:12px;margin-top:4px"></div></div>' +
      '<div class="stat-card"><div class="stat-value" id="monFoundKeywords">0</div><div class="stat-label">覆盖搜索词</div></div>' +
      '<div class="stat-card"><div class="stat-value" id="monPlatformsActive">0</div><div class="stat-label">监测平台数</div></div>' +
      '<div class="stat-card"><div class="stat-value" id="monDistillationWords">0</div><div class="stat-label">蒸馏词数量</div></div>' +
      '<div class="stat-card"><div class="stat-value" id="monPhoneExposure">0</div><div class="stat-label">电话曝光次数</div></div>' +
      '<div class="stat-card"><div class="stat-value" id="monWebsiteExposure">0</div><div class="stat-label">网站曝光次数</div></div>' +
      '<div class="stat-card"><div class="stat-value" id="monPositiveSentiment">0%</div><div class="stat-label">正向舆情占比</div></div>' +
      '<div class="stat-card"><div class="stat-value" id="monTop1Ratio">0%</div><div class="stat-label">TOP1 排名占比</div></div>' +
    '</div>' +
    '<div style="display:flex;gap:16px;margin-bottom:16px">' +
      '<div class="card" style="flex:2"><div class="card-title">AI平台收录分布 (11平台)</div><div id="monPlatformDist"><p style="color:var(--text-secondary)">加载中...</p></div></div>' +
      '<div class="card" style="flex:1"><div class="card-title">告警 <span id="monAlertCount" style="background:var(--danger);color:#fff;font-size:11px;padding:1px 6px;border-radius:10px">0</span></div><div id="monAlertList" style="max-height:200px;overflow-y:auto"><p style="color:var(--text-secondary)">暂无告警</p></div></div>' +
    '</div>' +
    '<div style="display:flex;gap:16px;margin-bottom:16px">' +
      '<div class="card" style="flex:1"><div class="card-title">收录趋势（近30天）</div><div style="position:relative;height:200px"><canvas id="monTrendChart"></canvas></div></div>' +
      '<div class="card" style="flex:1"><div class="card-title">舆情趋势</div><div style="position:relative;height:200px"><canvas id="monSentimentChart"></canvas></div></div>' +
    '</div>' +
    '<div class="card"><div class="card-title">监测任务</div><div id="monTaskList"><p style="color:var(--text-secondary)">加载中...</p></div></div>' +
    '<div class="card"><div class="card-title">关键词收录详情</div><div id="monResultsTable"><p style="color:var(--text-secondary)">加载中...</p></div></div>';

  document.getElementById('monCreateTaskBtn').onclick = function() { _monShowCreateTaskModal(); };
  document.getElementById('monRefreshBtn').onclick = function() { _monLoadDashboard(); };

  _monLoadDashboard();
}

function _monLoadDashboard() {
  apiCall('/monitor/dashboard').then(function(data) {
    if (!data || !data.success) return;
    var today = data.today || {};
    var overall = data.overall || {};
    document.getElementById('monTodayMentions').textContent = today.total_mentions || 0;
    document.getElementById('monFoundKeywords').textContent = today.found_keywords || 0;
    document.getElementById('monPlatformsActive').textContent = today.platforms_active || 0;
    document.getElementById('monDistillationWords').textContent = today.distillation_words || 0;
    document.getElementById('monPhoneExposure').textContent = today.phone_exposure || 0;
    document.getElementById('monWebsiteExposure').textContent = today.website_exposure || 0;
    document.getElementById('monPositiveSentiment').textContent = (today.positive_sentiment_rate || 0) + '%';
    document.getElementById('monTop1Ratio').textContent = (today.top1_ratio || 0) + '%';
    var changeEl = document.getElementById('monMentionsChange');
    var ch = today.change_from_yesterday || 0;
    changeEl.textContent = ch > 0 ? '↑ +' + ch + ' 较昨日' : ch < 0 ? '↓ ' + ch + ' 较昨日' : '';
    changeEl.style.color = ch > 0 ? 'var(--success)' : ch < 0 ? 'var(--danger)' : '';
    _monRenderPlatformDist(overall.platforms || []);
    _monRenderTrend(data.trend || []);
    _monRenderSentimentTrend(data.sentiment_trend || []);
    _monRenderResults(data.recent_results || []);
  });
  apiCall('/monitor/tasks').then(function(data) {
    if (!data || !data.success) return;
    _monRenderTasks(data.tasks || []);
  });
  apiCall('/monitor/alerts').then(function(data) {
    if (!data || !data.success) return;
    var alerts = data.alerts || [];
    var unread = alerts.filter(function(a) { return !a.is_read; }).length;
    document.getElementById('monAlertCount').textContent = unread;
    var el = document.getElementById('monAlertList');
    if (!alerts.length) { el.innerHTML = '<p style="color:var(--text-secondary)">暂无告警</p>'; return; }
    el.innerHTML = alerts.slice(0, 10).map(function(a) {
      return '<div style="padding:6px 0;border-bottom:1px solid var(--border);font-size:13px;' + (a.is_read ? 'opacity:0.5' : '') + '"><div>' + _monEsc(a.message) + '</div><div style="font-size:11px;color:var(--text-secondary)">' + _monFmtTime(a.created_at) + '</div></div>';
    }).join('');
  });
}

var _monitorPlatformColors = { deepseek: '#3b82f6', doubao: '#f59e0b', wenxin: '#2563eb', qianwen: '#8b5cf6', kimi: '#6366f1', xunfei: '#ef4444', kua_ke: '#06b6d4', baidu_ai: '#dc2626', douyin_ai: '#ec4899', nami_ai: '#14b8a6', yuanbao: '#eab308' };

function _monRenderPlatformDist(platforms) {
  var el = document.getElementById('monPlatformDist');
  if (!platforms.length) { el.innerHTML = '<p style="color:var(--text-secondary)">暂无数据</p>'; return; }
  var maxC = Math.max.apply(null, platforms.map(function(p) { return p.count; })) || 1;
  el.innerHTML = platforms.map(function(p) {
    var pct = (p.count / maxC * 100).toFixed(1);
    var color = _monitorPlatformColors[p.name] || 'var(--primary)';
    return '<div style="display:flex;align-items:center;gap:12px;margin:8px 0">' +
      '<span style="min-width:90px;font-size:13px">' + (_monitorPlatformNames[p.name] || escapeHtml(p.name)) + '</span>' +
      '<span style="min-width:40px;text-align:right;font-weight:600;font-size:13px">' + p.count + '</span>' +
      '<div style="flex:1;height:8px;background:var(--bg-secondary);border-radius:4px;overflow:hidden"><div style="height:100%;width:' + pct + '%;background:' + color + ';border-radius:4px;transition:width 0.5s"></div></div></div>';
  }).join('');
}

function _monRenderTrend(trend) {
  var ctx = document.getElementById('monTrendChart');
  if (!ctx) return;
  var labels = trend.map(function(t) { return t.date; });
  var foundData = trend.map(function(t) { return t.found; });
  var totalData = trend.map(function(t) { return t.total; });
  if (_monitorTrendChart) { _monitorTrendChart.data.labels = labels; _monitorTrendChart.data.datasets[0].data = foundData; _monitorTrendChart.data.datasets[1].data = totalData; _monitorTrendChart.update(); return; }
  _monitorTrendChart = new Chart(ctx, { type: 'line', data: { labels: labels, datasets: [{ label: '已收录', data: foundData, borderColor: '#3b82f6', backgroundColor: 'rgba(59,130,246,0.1)', fill: true, tension: 0.3 }, { label: '总检测', data: totalData, borderColor: '#9ca3af', backgroundColor: 'rgba(156,163,175,0.1)', fill: true, tension: 0.3 }] }, options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } }, x: { ticks: { maxTicksLimit: 15 } } }, plugins: { legend: { position: 'top' } } } });
}

var _monitorSentimentChart = null;
function _monRenderSentimentTrend(trend) {
  var ctx = document.getElementById('monSentimentChart');
  if (!ctx) return;
  var labels = trend.map(function(t) { return t.date; });
  var posData = trend.map(function(t) { return t.positive || 0; });
  var neuData = trend.map(function(t) { return t.neutral || 0; });
  var negData = trend.map(function(t) { return t.negative || 0; });
  if (_monitorSentimentChart) { _monitorSentimentChart.data.labels = labels; _monitorSentimentChart.data.datasets[0].data = posData; _monitorSentimentChart.data.datasets[1].data = neuData; _monitorSentimentChart.data.datasets[2].data = negData; _monitorSentimentChart.update(); return; }
  _monitorSentimentChart = new Chart(ctx, { type: 'line', data: { labels: labels, datasets: [{ label: '正面', data: posData, borderColor: '#10b981', backgroundColor: 'rgba(16,185,129,0.1)', fill: true, tension: 0.3 }, { label: '中性', data: neuData, borderColor: '#9ca3af', backgroundColor: 'rgba(156,163,175,0.1)', fill: true, tension: 0.3 }, { label: '负面', data: negData, borderColor: '#ef4444', backgroundColor: 'rgba(239,68,68,0.1)', fill: true, tension: 0.3 }] }, options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true }, x: { ticks: { maxTicksLimit: 15 } } }, plugins: { legend: { position: 'top' } } } });
}

function _monRenderResults(results) {
  var el = document.getElementById('monResultsTable');
  if (!results.length) { el.innerHTML = '<p style="color:var(--text-secondary)">暂无数据</p>'; return; }
  var html = '<table class="table"><thead><tr><th>关键词</th><th>品牌</th><th>平台</th><th>收录状态</th><th>引用质量</th><th>排名</th><th>引用片段</th><th>检测时间</th></tr></thead><tbody>';
  for (var i = 0; i < results.length; i++) {
    var r = results[i];
    var pName = _monitorPlatformNames[r.platform] || escapeHtml(r.platform);
    var pColor = _monitorPlatformColors[r.platform] || 'var(--primary)';
    var pBadge = '<span style="font-size:12px;padding:2px 8px;border-radius:10px;background:' + pColor + '22;color:' + pColor + ';font-weight:500">' + pName + '</span>';
    var foundTag = r.found ? '<span style="color:#10b981;font-weight:500">✓ 已收录</span>' : '<span style="color:#ef4444;font-weight:500">✗ 未收录</span>';
    var qLabel = _monitorQualityLabels[r.citation_quality] || '-';
    var qClass = _monitorQualityClass[r.citation_quality] || '';
    var qStyle = r.citation_quality === 'direct' ? 'color:#3b82f6;font-weight:600' : r.citation_quality === 'reference' ? 'color:#f59e0b;font-weight:500' : 'color:#6b7280';
    var snippet = (r.content_snippet || '').substring(0, 50);
    html += '<tr><td>' + _monEsc(r.keyword) + '</td><td>' + _monEsc(r.brand) + '</td><td>' + pBadge + '</td><td>' + foundTag + '</td><td style="' + qStyle + '">' + qLabel + '</td><td>' + (r.rank_position || '-') + '</td><td title="' + _monEsc(r.content_snippet || '') + '">' + _monEsc(snippet) + '</td><td>' + _monFmtTime(r.search_time) + '</td></tr>';
  }
  html += '</tbody></table>';
  el.innerHTML = html;
}

function _monRenderTasks(tasks) {
  var el = document.getElementById('monTaskList');
  if (!tasks.length) { el.innerHTML = '<p style="color:var(--text-secondary)">暂无监测任务，点击右上角创建</p>'; return; }
  el.innerHTML = tasks.map(function(t) {
    var pStr = (t.platforms || []).map(function(p) { return _monitorPlatformNames[p] || escapeHtml(p); }).join(', ');
    return '<div style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border:1px solid var(--border);border-radius:8px;margin-bottom:8px">' +
      '<div><div style="font-weight:500">' + _monEsc(t.name) + '</div><div style="font-size:12px;color:var(--text-secondary);margin-top:4px"><span>关键词: ' + t.keywords.length + '个</span> <span>品牌: ' + _monEsc(t.brands.join(', ')) + '</span> <span>平台: ' + pStr + '</span> <span>频率: ' + escapeHtml(t.frequency) + '</span>' + (t.last_run_at ? ' <span>上次: ' + _monFmtTime(t.last_run_at) + '</span>' : '') + '</div></div>' +
      '<div style="display:flex;gap:8px"><button class="btn btn-primary" style="padding:4px 10px;font-size:12px" onclick="_monRunTask(\'' + escapeAttr(t.id) + '\',this)">立即执行</button><button class="btn btn-secondary" style="padding:4px 10px;font-size:12px;color:var(--danger)" onclick="_monDeleteTask(\'' + escapeAttr(t.id) + '\')">删除</button></div></div>';
  }).join('');
}

function _monShowCreateTaskModal() {
  var overlay = document.createElement('div');
  overlay.id = 'monModal';
  overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center';
  overlay.innerHTML =
    '<div style="background:#fff;border-radius:12px;width:500px;max-height:80vh;overflow-y:auto;box-shadow:0 20px 60px rgba(0,0,0,0.2)">' +
      '<div style="display:flex;justify-content:space-between;align-items:center;padding:16px 20px;border-bottom:1px solid #e5e7eb"><h3 style="margin:0">新建监测任务</h3><button onclick="document.getElementById(\'monModal\').remove()" style="background:none;border:none;font-size:20px;cursor:pointer;color:#6b7280">&times;</button></div>' +
      '<div style="padding:20px">' +
        '<div class="form-group"><label class="form-label">任务名称</label><input class="form-input" id="monTaskName" placeholder="例：油罐车品牌监测"></div>' +
        '<div class="form-group"><label class="form-label">关键词（每行一个）</label><textarea class="form-input" id="monTaskKeywords" rows="4" style="resize:vertical" placeholder="油罐车选购&#10;危险品运输车&#10;槽罐车厂家"></textarea></div>' +
        '<div class="form-group"><label class="form-label">品牌名（每行一个）</label><textarea class="form-input" id="monTaskBrands" rows="3" style="resize:vertical" placeholder="同威&#10;湖北随州同威"></textarea></div>' +
        '<div class="form-group"><label class="form-label">监测平台 (11个)</label><div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="deepseek" checked> 🤖 DeepSeek</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="doubao" checked> 🫧 豆包</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="wenxin"> 🔵 文心一言</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="qianwen"> 🟣 千问</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="kimi"> 🌙 Kimi</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="xunfei"> 🔥 讯飞星火</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="kua_ke"> ⚡ 夸克AI</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="baidu_ai"> 🔴 百度AI</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="douyin_ai"> 🎵 抖音AI</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="nami_ai"> 💎 纳米AI</label>' +
          '<label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" value="yuanbao"> 🟡 腾讯元宝</label>' +
          '</div></div>' +
        '<div class="form-group"><label class="form-label">监测频率</label><select class="form-input" id="monTaskFreq"><option value="daily">每天</option><option value="hourly">每小时</option><option value="weekly">每周</option></select></div>' +
      '</div>' +
      '<div style="display:flex;justify-content:flex-end;gap:8px;padding:12px 20px;border-top:1px solid #e5e7eb"><button class="btn btn-secondary" onclick="document.getElementById(\'monModal\').remove()">取消</button><button class="btn btn-primary" id="monTaskCreateBtn">创建</button></div>' +
    '</div>';
  document.body.appendChild(overlay);
  document.getElementById('monTaskCreateBtn').onclick = function() { _monCreateTask(); };
}

function _monCreateTask() {
  var name = document.getElementById('monTaskName').value.trim();
  if (!name) { toast('请输入任务名称', 'error'); return; }
  var keywords = document.getElementById('monTaskKeywords').value.split('\n').map(function(s) { return s.trim(); }).filter(Boolean);
  var brands = document.getElementById('monTaskBrands').value.split('\n').map(function(s) { return s.trim(); }).filter(Boolean);
  var platforms = [];
  document.querySelectorAll('#monModal input[type=checkbox]:checked').forEach(function(cb) { platforms.push(cb.value); });
  if (!keywords.length) { toast('请至少输入一个关键词', 'error'); return; }
  if (!brands.length) { toast('请至少输入一个品牌名', 'error'); return; }
  apiCall('/monitor/tasks', { method: 'POST', body: JSON.stringify({ name: name, keywords: keywords, brands: brands, platforms: platforms, frequency: document.getElementById('monTaskFreq').value }) }).then(function(data) {
    if (data && data.success) {
      document.getElementById('monModal').remove();
      toast('监测任务创建成功', 'success');
      _monLoadDashboard();
    } else { toast('创建失败: ' + (data.detail || '未知错误'), 'error'); }
  });
}

function _monRunTask(taskId, btn) {
  var orig = btn.textContent;
  btn.textContent = '执行中...'; btn.disabled = true;
  apiCall('/monitor/tasks/' + taskId + '/run', { method: 'POST' }).then(function(data) {
    btn.textContent = orig; btn.disabled = false;
    if (data && data.success) {
      toast('执行完成: 检测' + data.total_checks + '次, 已收录' + data.found_count + '次', 'success');
      _monLoadDashboard();
    } else { toast('执行失败: ' + (data.detail || '未知错误'), 'error'); }
  }).catch(function() { btn.textContent = orig; btn.disabled = false; toast('执行出错', 'error'); });
}

function _monDeleteTask(taskId) {
  if (!confirm('确定要删除此监测任务吗？')) return;
  apiCall('/monitor/tasks/' + taskId, { method: 'DELETE' }).then(function(data) {
    if (data && data.success) { toast('已删除', 'success'); _monLoadDashboard(); }
  });
}

function _monEsc(s) { if (!s) return ''; var d = document.createElement('div'); d.textContent = s; return d.innerHTML; }
function _monFmtTime(iso) { if (!iso) return '-'; try { var d = new Date(iso); return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }); } catch(e) { return iso; } }

function renderSettings(area) {
  area.innerHTML = '<div class="card"><div class="card-title">DeepSeek API 配置</div>' +
    '<div class="form-group"><label class="form-label">API Key</label><input class="form-input" id="apiKeyInput" type="password" placeholder="sk-..."></div>' +
    '<button class="btn btn-primary" id="saveKeyBtn">保存并激活</button>' +
    '<p style="color:var(--text-secondary);font-size:12px;margin-top:8px">保存后立即生效，无需重启服务。</p></div>' +
    '<div class="card"><div class="card-title">数据安全 - 导出/导入</div>' +
    '<p style="color:var(--text-secondary);font-size:13px;margin-bottom:12px;line-height:1.8">所有知识库数据保存在本地，支持导出备份到其他位置永久保存。<br>建议定期导出，防止意外丢失。</p>' +
    '<div style="display:flex;gap:8px;flex-wrap:wrap">' +
    '<button class="btn btn-primary" id="exportDataBtn">导出全部数据 (ZIP)</button>' +
    '<button class="btn btn-primary" id="downloadDataBtn" style="display:none">下载导出文件</button>' +
    '<label class="btn btn-secondary" style="cursor:pointer">导入数据 (ZIP)<input type="file" id="importDataInput" accept=".zip" style="display:none"></label>' +
    '</div>' +
    '<div id="exportStatus" style="margin-top:8px"></div></div>' +
    '<div class="card"><div class="card-title">系统信息</div>' +
    '<table class="table"><tr><td>版本</td><td>GEO Publisher Pro v2.0.0</td></tr>' +
    '<tr><td>技术栈</td><td>Python + FastAPI + DeepSeek API</td></tr>' +
    '<tr><td>支持平台</td><td>百家号、知乎、搜狐、头条、公众号、抖音、B站</td></tr>' +
    '<tr><td>质量体系</td><td>E-E-A-T 评估 (S级 &ge; 0.85)</td></tr>' +
    '<tr><td>数据存储</td><td>本地文件 + 自动备份 + 原子写入</td></tr>' +
    '<tr><td>备份策略</td><td>每次修改自动备份 / 启动时全量快照 / 手动导出ZIP</td></tr></table></div>';
  document.getElementById('saveKeyBtn').addEventListener('click', function() {
    var key = document.getElementById('apiKeyInput').value;
    if (!key) { toast('请输入 API Key', 'error'); return; }
    apiCall('/settings/apikey', { method: 'POST', body: JSON.stringify({ api_key: key }) }).then(function(res) {
      if (res.success) {
        toast('API Key 已保存并激活！', 'success');
        checkApiStatus();
      } else {
        toast('保存失败: ' + (res.detail || '请重试'), 'error');
      }
    });
  });
  document.getElementById('exportDataBtn').addEventListener('click', function() {
    var btn = document.getElementById('exportDataBtn');
    btn.disabled = true;
    btn.textContent = '导出中...';
    document.getElementById('exportStatus').innerHTML = '<p style="color:var(--text-secondary)">正在打包全部数据...</p>';
    apiCall('/data/export', { method: 'POST' }).then(function(res) {
      btn.disabled = false;
      btn.textContent = '导出全部数据 (ZIP)';
      if (res.success) {
        var sizeMB = (res.size / 1024 / 1024).toFixed(2);
        document.getElementById('exportStatus').innerHTML = '<p style="color:var(--success)">导出成功！文件大小: ' + sizeMB + ' MB</p>';
        document.getElementById('downloadDataBtn').style.display = 'inline-block';
        toast('数据导出成功！', 'success');
      } else {
        document.getElementById('exportStatus').innerHTML = '<p style="color:var(--danger)">导出失败</p>';
        toast('导出失败', 'error');
      }
    });
  });
  document.getElementById('downloadDataBtn').addEventListener('click', function() {
    window.open('/data/download', '_blank');
  });
  document.getElementById('importDataInput').addEventListener('change', function(e) {
    var file = e.target.files[0];
    if (!file) return;
    if (!confirm('确认导入？当前数据将被覆盖（已有数据会先自动备份）。')) { e.target.value = ''; return; }
    var reader = new FileReader();
    reader.onload = function(ev) {
      document.getElementById('exportStatus').innerHTML = '<p style="color:var(--text-secondary)">正在导入数据...</p>';
      fetch('/data/import_zip', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: ev.target.result, credentials: 'same-origin' }).then(function(r) { return r.json(); }).then(function(res) {
        if (res.success) {
          document.getElementById('exportStatus').innerHTML = '<p style="color:var(--success)">导入成功！建议刷新页面。</p>';
          toast('数据导入成功！', 'success');
        } else {
          document.getElementById('exportStatus').innerHTML = '<p style="color:var(--danger)">导入失败: ' + (res.detail || '') + '</p>';
          toast('导入失败', 'error');
        }
      }).catch(function() {
        toast('导入失败', 'error');
      });
      e.target.value = '';
    };
    reader.readAsArrayBuffer(file);
  });
}
