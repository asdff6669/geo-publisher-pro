var API = '';
var currentIndustry = null;
var currentUser = null;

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
        el.innerHTML = '<span style="color:var(--success)">' + (res.user.display_name || res.user.username) + '</span>';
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
    dashboard: '控制面板', industries: '行业管理', knowledge: '知识库',
    content: '内容生成', publish: '发布管理', monitor: '效果监测', settings: '系统设置'
  };
  document.querySelector('.page-title').textContent = titleMap[page] || page;
  var area = document.getElementById('contentArea');
  area.innerHTML = '<p style="color:var(--text-secondary)">加载中...</p>';
  try {
    switch (page) {
      case 'dashboard': renderDashboard(area); break;
      case 'industries': renderIndustries(area); break;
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
      el.innerHTML = '● API 已配置 (' + (res.api_key_prefix || '') + ')';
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
        html += '<tr><td>' + (c.title || '') + '</td><td>' + (c.industry_id || '') + '</td><td style="color:' + scoreColor + '">' + (c.grade || 'N/A') + ' (' + score + ')</td><td>' + (c.created_at || '') + '</td></tr>';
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
      cardsHtml += '<div class="card industry-card" data-id="' + ind.id + '" onclick="selectIndustry(\'' + ind.id + '\')">' +
        '<div class="card-title">' + ind.name + '</div>' +
        '<p style="color:var(--text-secondary);font-size:13px;margin:8px 0">' + (ind.description || '无描述') + '</p>' +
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

function renderKnowledge(area) {
  apiCall('/industries').then(function(data) {
    var registry = data.registry || [];
    var industries = registry.map(function(i) { return { id: i.id, name: i.name }; });
    var opts = '';
    for (var i = 0; i < industries.length; i++) {
      opts += '<option value="' + industries[i].id + '">' + industries[i].name + '</option>';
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
        if (images.length > 0) {
          for (var j = 0; j < Math.min(images.length, 3); j++) {
            imgHtml += '<img src="' + images[j].url + '" style="width:40px;height:40px;object-fit:cover;border-radius:4px;margin-right:2px;cursor:pointer" onclick="showProductImages(\'' + indId + '\',\'' + name.replace(/'/g, "\\'") + '\')" title="' + (images[j].description || '') + '">';
          }
          if (images.length > 3) imgHtml += '<span style="font-size:11px;color:var(--text-secondary)">+' + (images.length - 3) + '</span>';
        }
        html += '<tr><td>' + name + '</td><td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + desc + '</td><td>' + (p.price_range || p.price || '-') + '</td><td>' + imgHtml + '</td><td>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="showProductImages(\'' + indId + '\',\'' + name.replace(/'/g, "\\'") + '\')">图片</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="editProduct(\'' + indId + '\',decodeURIComponent(\'' + pJson + '\'))">编辑</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;color:var(--danger)" onclick="deleteProduct(\'' + indId + '\',\'' + name.replace(/'/g, "\\'") + '\')">删除</button></td></tr>';
      }
      html += '</tbody></table>';
      el.innerHTML = html;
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
        html += '<tr><td>' + (m.name || '-') + '</td><td>' + (m.description || '-') + '</td><td>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="editManufacturer(\'' + indId + '\',decodeURIComponent(\'' + mJson + '\'))">编辑</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;color:var(--danger)" onclick="deleteManufacturer(\'' + indId + '\',\'' + (m.name || '').replace(/'/g, "\\'") + '\')">删除</button></td></tr>';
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
        html += '<tr><td>' + k + '</td><td>' + val + '</td><td>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="editMarketData(\'' + indId + '\',\'' + k.replace(/'/g, "\\'") + '\',decodeURIComponent(\'' + valEnc + '\'))">编辑</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;color:var(--danger)" onclick="deleteMarketData(\'' + indId + '\',\'' + k.replace(/'/g, "\\'") + '\')">删除</button></td></tr>';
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
        html += '<tr><td>' + k + '</td><td style="max-width:300px;overflow:hidden;text-overflow:ellipsis">' + val + '</td><td>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;margin-right:4px" onclick="editFact(\'' + indId + '\',\'' + k.replace(/'/g, "\\'") + '\',decodeURIComponent(\'' + fJson + '\'))">编辑</button>' +
          '<button class="btn btn-secondary" style="padding:2px 8px;font-size:12px;color:var(--danger)" onclick="deleteFact(\'' + indId + '\',\'' + k.replace(/'/g, "\\'") + '\')">删除</button></td></tr>';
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

function showProductImages(indId, productName) {
  apiCall('/knowledge/' + indId + '/products/' + encodeURIComponent(productName) + '/images').then(function(res) {
    if (!res.success) { toast('获取图片失败', 'error'); return; }
    var images = res.images || [];
    var typeLabels = {product_main: '产品主图', product_detail: '细节图', certificate: '证书图', scene: '场景图'};
    var imgListHtml = '';
    for (var i = 0; i < images.length; i++) {
      var img = images[i];
      imgListHtml += '<div style="display:inline-block;margin:8px;text-align:center;vertical-align:top">' +
        '<img src="' + img.url + '" style="width:120px;height:90px;object-fit:cover;border-radius:6px;border:1px solid var(--border)"><br>' +
        '<span style="font-size:11px;color:var(--text-secondary)">' + (typeLabels[img.type] || img.type) + '</span><br>' +
        '<span style="font-size:11px;max-width:120px;display:inline-block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + (img.description || '') + '</span><br>' +
        '<button class="btn btn-secondary" style="padding:1px 6px;font-size:10px;color:var(--danger);margin-top:4px" onclick="deleteProductImage(\'' + indId + '\',\'' + productName.replace(/'/g, "\\'") + '\',\'' + img.url + '\')">删除</button>' +
        '</div>';
    }
    if (images.length === 0) {
      imgListHtml = '<p style="color:var(--text-secondary);margin:12px 0">暂无图片，点击下方上传</p>';
    }
    var body = '<div id="productImageList" style="margin-bottom:16px">' + imgListHtml + '</div>' +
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
      'ondrop="event.preventDefault();this.style.borderColor=\'var(--border)\';handleImageDrop(event,\'' + indId + '\',\'' + productName.replace(/'/g, "\\'") + '\')">' +
      '<p style="margin:0;color:var(--text-secondary)">点击选择图片 或 拖拽到此处</p>' +
      '<p style="margin:4px 0 0;font-size:12px;color:var(--text-secondary)">支持 jpg/png，单文件最大5MB</p>' +
      '</div>' +
      '<input type="file" id="imgFileInput" accept="image/jpeg,image/png,image/jpg" style="display:none" onchange="handleImageUpload(this.files,\'' + indId + '\',\'' + productName.replace(/'/g, "\\'") + '\')">' +
      '<div id="imgUploadStatus" style="margin-top:8px"></div>' +
      '</div>';
    showModal('产品图片 - ' + productName, body, function() { closeModal(); loadKnowledgeData(indId); });
    var saveBtn = document.getElementById('modalSaveBtn');
    if (saveBtn) { saveBtn.textContent = '完成'; }
  });
}

function handleImageUpload(files, indId, productName) {
  if (!files || files.length === 0) return;
  var file = files[0];
  if (file.size > 5 * 1024 * 1024) { toast('文件超过5MB限制', 'error'); return; }
  if (!['image/jpeg', 'image/png', 'image/jpg'].includes(file.type)) { toast('仅支持jpg/png格式', 'error'); return; }
  var imgType = document.getElementById('imgUploadType') ? document.getElementById('imgUploadType').value : 'product_main';
  var imgDesc = document.getElementById('imgUploadDesc') ? document.getElementById('imgUploadDesc').value.trim() : '';
  var formData = new FormData();
  formData.append('file', file);
  formData.append('image_type', imgType);
  formData.append('description', imgDesc || file.name);
  var statusEl = document.getElementById('imgUploadStatus');
  if (statusEl) statusEl.innerHTML = '<p style="color:var(--text-secondary)">上传中...</p>';
  fetch('/knowledge/' + indId + '/products/' + encodeURIComponent(productName) + '/upload-image', {
    method: 'POST', body: formData, credentials: 'same-origin'
  }).then(function(r) { return r.json(); }).then(function(res) {
    if (res.success) {
      toast('图片上传成功！', 'success');
      if (statusEl) statusEl.innerHTML = '<p style="color:var(--success)">上传成功！</p>';
      showProductImages(indId, productName);
    } else {
      toast('上传失败: ' + (res.detail || ''), 'error');
      if (statusEl) statusEl.innerHTML = '<p style="color:var(--danger)">上传失败: ' + (res.detail || '') + '</p>';
    }
  }).catch(function(e) {
    toast('上传失败', 'error');
    if (statusEl) statusEl.innerHTML = '<p style="color:var(--danger)">上传失败</p>';
  });
  var fileInput = document.getElementById('imgFileInput');
  if (fileInput) fileInput.value = '';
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
  var body = '<div class="form-group"><label class="form-label">产品名称</label><input class="form-input" id="editProductName" value="' + (p.name || p.model || '').replace(/"/g, '&quot;') + '"></div>' +
    '<div class="form-group"><label class="form-label">产品详细描述</label><textarea class="form-input" id="editProductDesc" rows="4">' + (p.description || '').replace(/</g, '&lt;') + '</textarea></div>' +
    '<div class="form-group"><label class="form-label">关键特点（逗号分隔）</label><input class="form-input" id="editProductFeatures" value="' + featStr.replace(/"/g, '&quot;') + '"></div>' +
    '<div class="form-group"><label class="form-label">价格区间</label><input class="form-input" id="editProductPrice" value="' + (p.price_range || p.price || '').replace(/"/g, '&quot;') + '"></div>';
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
  var body = '<div class="form-group"><label class="form-label">厂家名称</label><input class="form-input" id="editMfrName" value="' + (m.name || '').replace(/"/g, '&quot;') + '"></div>' +
    '<div class="form-group"><label class="form-label">厂家描述</label><textarea class="form-input" id="editMfrDesc" rows="4">' + (m.description || '').replace(/</g, '&lt;') + '</textarea></div>';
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
  var body = '<div class="form-group"><label class="form-label">数据项名称</label><input class="form-input" id="editMarketKey" value="' + key.replace(/"/g, '&quot;') + '"></div>' +
    '<div class="form-group"><label class="form-label">数据值</label><input class="form-input" id="editMarketValue" value="' + String(val).replace(/"/g, '&quot;') + '"></div>';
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
  var body = '<div class="form-group"><label class="form-label">事实类别</label><input class="form-input" id="editFactCategory" value="' + category.replace(/"/g, '&quot;') + '"></div>' +
    '<div class="form-group"><label class="form-label">事实内容</label><textarea class="form-input" id="editFactData" rows="4">' + factStr.replace(/</g, '&lt;') + '</textarea></div>';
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
      opts += '<option value="' + industries[i].id + '">' + industries[i].name + '</option>';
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
      toast('AI 正在生成内容，请稍候...', 'info');
      var btn = document.getElementById('generateBtn');
      btn.disabled = true;
      btn.textContent = '生成中...';
      apiCall('/content/generate', {
        method: 'POST',
        body: JSON.stringify({ industry_id: industryId, keyword: keyword, platform: platform, content_type: contentType })
      }).then(function(res) {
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
            '<h4 style="margin:12px 0 8px">' + (res.content ? (res.content.title || '无标题') : '无标题') + '</h4>' +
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
                  var w = window.open('', '_blank', 'width=420,height=800');
                  w.document.write(data.html);
                  w.document.close();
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
          contentEl.innerHTML = '<p style="color:var(--danger)">' + msg + '</p>';
        }
      });
    });
  });
}

function renderPublish(area) {
  apiCall('/contents').then(function(contentsRes) {
    var contents = contentsRes.contents || [];
    var itemsHtml = '';
    for (var i = 0; i < contents.length; i++) {
      var c = contents[i];
      itemsHtml += '<div class="publish-item" data-id="' + c.id + '">' +
        '<div><strong>' + c.title + '</strong><span class="tag tag-blue" style="margin-left:8px">' + c.industry_id + '</span>' +
        '<span class="tag tag-green" style="margin-left:4px">' + (c.grade || 'N/A') + '</span></div>' +
        '<div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">' +
        '<label><input type="checkbox" class="plat-check" value="baijiahao" checked> 百家号</label>' +
        '<label><input type="checkbox" class="plat-check" value="zhihu"> 知乎</label>' +
        '<label><input type="checkbox" class="plat-check" value="toutiao"> 头条</label>' +
        '<button class="btn btn-secondary" style="padding:2px 10px;font-size:12px;margin-left:auto;color:var(--danger)" onclick="deleteContent(\'' + c.id + '\')">删除</button></div></div>';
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
            promises.push(apiCall('/publish/execute', { method: 'POST', body: JSON.stringify({ content_id: contentId, platforms: platforms }) }).then(function(res) {
              if (res.success) { successCount++; } else { failCount++; }
            }));
          })(items[i]);
        }
        Promise.all(promises).then(function() {
          if (successCount > 0) {
            toast('发布完成！成功 ' + successCount + ' 条' + (failCount > 0 ? '，失败 ' + failCount + ' 条' : ''), successCount > 0 && failCount === 0 ? 'success' : 'warning');
          } else if (failCount > 0) {
            toast('发布失败', 'error');
          } else {
            toast('请至少为一个内容选择发布平台', 'error');
          }
          loadPublishRecords();
        });
      });
    }
    loadPublishRecords();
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
    var html = '<table class="table"><thead><tr><th>标题</th><th>平台</th><th>状态</th><th>时间</th></tr></thead><tbody>';
    for (var i = 0; i < res.records.length; i++) {
      var r = res.records[i];
      var statusTag = r.status === 'published' ? '<span class="tag tag-green">已发布</span>' :
                      r.status === 'draft' ? '<span class="tag tag-yellow">草稿</span>' :
                      '<span class="tag tag-blue">处理中</span>';
      html += '<tr><td>' + (r.title || '-') + '</td><td>' + r.platform + '</td><td>' + statusTag + '</td><td>' + r.time + '</td></tr>';
    }
    html += '</tbody></table>';
    el.innerHTML = html;
  });
}

function deleteContent(contentId) {
  if (!confirm('确认删除该内容？删除后不可恢复。')) return;
  fetch('/content/' + contentId, { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin' }).then(function(r) { return r.json(); }).then(function(res) {
    if (res.success) { toast('内容已删除', 'success'); renderPublish(document.getElementById('contentArea')); }
    else { toast('删除失败: ' + (res.detail || ''), 'error'); }
  }).catch(function() { toast('删除失败', 'error'); });
}

function renderMonitor(area) {
  area.innerHTML = '<div class="card"><div class="card-title">发布效果概览</div><div id="monitorStats"><p style="color:var(--text-secondary)">加载中...</p></div></div>' +
    '<div class="card"><div class="card-title">详细发布记录</div><div id="monitorRecords"><p style="color:var(--text-secondary)">加载中...</p></div></div>';
  apiCall('/stats').then(function(statsRes) {
    var statsEl = document.getElementById('monitorStats');
    if (statsRes && statsRes.success) {
      statsEl.innerHTML = '<div class="stats-grid">' +
        '<div class="stat-card"><div class="stat-value">' + statsRes.industries + '</div><div class="stat-label">行业数</div></div>' +
        '<div class="stat-card"><div class="stat-value">' + statsRes.products + '</div><div class="stat-label">产品数</div></div>' +
        '<div class="stat-card"><div class="stat-value">' + statsRes.contents + '</div><div class="stat-label">已生成内容</div></div>' +
        '<div class="stat-card"><div class="stat-value">' + statsRes.published + '</div><div class="stat-label">已发布</div></div>' +
        '</div>';
    }
  });
  apiCall('/publish/records').then(function(recordsRes) {
    var recordsEl = document.getElementById('monitorRecords');
    if (!recordsRes || !recordsRes.success || !recordsRes.records || recordsRes.total === 0) {
      recordsEl.innerHTML = '<p style="color:var(--text-secondary)">暂无发布记录。先去「发布管理」发布内容吧！</p>';
      return;
    }
    var html = '<p style="color:var(--text-secondary);margin-bottom:12px">共 ' + recordsRes.total + ' 条记录</p>';
    html += '<table class="table"><thead><tr><th>内容ID</th><th>行业</th><th>平台</th><th>状态</th><th>标题</th><th>发布时间</th></tr></thead><tbody>';
    for (var i = 0; i < recordsRes.records.length; i++) {
      var r = recordsRes.records[i];
      var statusTag = r.status === 'published' ? '<span class="tag tag-green">已发布</span>' :
                      r.status === 'draft' ? '<span class="tag tag-yellow">草稿</span>' :
                      '<span class="tag tag-blue">处理中</span>';
      html += '<tr><td>' + (r.content_id || '-') + '</td><td>' + (r.industry_id || '-') + '</td><td>' + r.platform + '</td><td>' + statusTag + '</td><td>' + (r.title || '-') + '</td><td>' + r.time + '</td></tr>';
    }
    html += '</tbody></table>';
    recordsEl.innerHTML = html;
  });
}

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
