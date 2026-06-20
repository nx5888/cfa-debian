/**
 * CFA MG模式 - 全局审批通知组件 v7
 * =================================
 * 双栏悬浮通知：左栏审批通知 + 右栏裁决信号推送
 * 左右排列共同居中
 */
(function() {
  'use strict';

  if (window.__cfa_approval_notify__) return;
  window.__cfa_approval_notify__ = true;

  const API = window.location.origin;
  const APPROVAL_URL = API + '/approval';
  const POLL_INTERVAL = 10000; // 10秒
  const SIGNAL_POLL_INTERVAL = 15000; // 信号轮询间隔15秒

  let pollTimer = null;
  let signalPollTimer = null;

  const OP_MAP = {
    'config': '配置变更',
    'arch_change': '架构变更',
    'delete': '删除操作',
    'code_change': '代码变更'
  };

  const GATE_MAP = {
    'G1': '意图审查',
    'G2': '路径审查',
    'G3': '方案审查',
    'G4': '盲点检查',
    'G5': '结论验证',
    'G6': '执行确认',
    'G7': '最终确认'
  };

  let lastCount = 0;

  let notificationEl = null;
  let signalBarEl = null;
  let badgeEl = null;

  // ── 创建双栏通知UI ──
  function createUI() {
    // 容器：包裹双栏，居中于顶部
    var container = document.createElement('div');
    container.id = 'cfa-notify-container';
    container.style.cssText = [
      'position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:99999;',
      'display:flex;gap:10px;align-items:stretch;',
      'font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;',
      'pointer-events:none;',
    ].join('');
    document.body.appendChild(container);

    // ── 空闲心跳指示器（两者都隐藏时显示） ──
    var idleDot = document.createElement('div');
    idleDot.id = 'cfa-idle-dot';
    idleDot.style.cssText = 'pointer-events:auto;display:none;padding:4px 6px;align-items:center;gap:6px;cursor:default;background:rgba(34,197,94,0.12);border-radius:20px;border:1px solid rgba(34,197,94,0.2);';
    idleDot.innerHTML = '<span class="dot" style="width:8px;height:8px;border-radius:50%;background:#22c55e;display:block;"></span><span style="font-size:12px;color:#22c55e;font-weight:500;">CFA</span>';
    container.appendChild(idleDot);

    // ── 左栏：审批通知 ──
    notificationEl = document.createElement('div');
    notificationEl.id = 'cfa-approval-bar';
    notificationEl.style.cssText = [
      'pointer-events:auto;',
      'background:linear-gradient(135deg,rgba(80,80,80,0.30) 0%,rgba(60,60,60,0.30) 100%);',
      'backdrop-filter:blur(8px);color:#fff;padding:8px 14px;display:flex;',
      'align-items:center;gap:8px;',
      'font-size:13px;box-shadow:0 2px 8px rgba(0,0,0,0.15);',
      'border-radius:10px;cursor:grab;user-select:none;',
      'min-width:200px;max-width:320px;transition:box-shadow 0.2s,background 0.3s,border-color 0.3s;',
      'animation:cfa-slide-up 0.3s ease-out;white-space:nowrap;border:1px solid rgba(200,200,200,0.2);',
    ].join('');
    notificationEl.innerHTML = [
      '<span class="cfa-icon" style="font-size:16px;flex-shrink:0;">\u{1F512}</span>',
      '<span class="cfa-text" style="flex:1;overflow:hidden;text-overflow:ellipsis;">审批通知</span>',
      '<span class="cfa-count" id="cfa-bar-count" style="background:rgba(255,255,255,0.25);padding:1px 8px;border-radius:10px;font-weight:600;font-size:12px;flex-shrink:0;">0</span>',
      '<button class="cfa-btn" style="background:#fff;color:#f4212e;border:none;padding:3px 10px;border-radius:14px;font-weight:600;cursor:pointer;font-size:12px;flex-shrink:0;" onclick="location.href=\'' + APPROVAL_URL + '\'">审批</button>',
      '<button class="cfa-close" style="background:none;border:none;color:rgba(255,255,255,0.7);font-size:16px;cursor:pointer;padding:0 2px;line-height:1;flex-shrink:0;" title="关闭">&times;</button>',
    ].join('');
    container.appendChild(notificationEl);

    // 左栏关闭
    notificationEl.querySelector('.cfa-close').addEventListener('click', function(e) {
      e.stopPropagation();
      notificationEl.style.display = 'none';
      if (badgeEl) badgeEl.classList.add('visible');
      sessionStorage.setItem('cfa_approval_bar_closed', '1');
    });

    // 左栏拖动
    (function setupDrag(el) {
      var isDragging = false, startX, startY, startLeft, startTop;
      el.addEventListener('mousedown', function(e) {
        if (e.target.closest('.cfa-btn') || e.target.closest('.cfa-close')) return;
        isDragging = true;
        startX = e.clientX; startY = e.clientY;
        var rect = el.getBoundingClientRect();
        startLeft = rect.left; startTop = rect.top;
        container.style.transform = 'none';
        container.style.left = '0px';
        var contRect = container.getBoundingClientRect();
        container.style.left = contRect.left + 'px';
        e.preventDefault();
      });
      document.addEventListener('mousemove', function(e) {
        if (!isDragging) return;
        container.style.left = (startLeft + e.clientX - startX) + 'px';
        container.style.top = (startTop + e.clientY - startY) + 'px';
      });
      document.addEventListener('mouseup', function() { isDragging = false; });
    })(notificationEl);

    // ── 右栏：裁决信号推送 ──
    signalBarEl = document.createElement('div');
    signalBarEl.id = 'cfa-signal-bar';
    signalBarEl.style.cssText = [
      'pointer-events:auto;',
      'background:linear-gradient(135deg,rgba(0,102,204,0.65) 0%,rgba(0,77,153,0.65) 100%);',
      'backdrop-filter:blur(8px);color:#fff;padding:8px 14px;display:none;',
      'align-items:center;gap:8px;',
      'font-size:13px;box-shadow:0 2px 12px rgba(0,102,204,0.3);',
      'border-radius:10px;cursor:grab;user-select:none;',
      'min-width:200px;max-width:320px;transition:box-shadow 0.2s;',
      'animation:cfa-slide-up 0.3s ease-out;white-space:nowrap;',
    ].join('');
    signalBarEl.innerHTML = [
      '<span class="cfa-icon" style="font-size:16px;flex-shrink:0;">\u{1F4C8}</span>',
      '<span class="cfa-text" style="flex:1;overflow:hidden;text-overflow:ellipsis;">裁决信号</span>',
      '<span class="cfa-signal-badge" id="cfa-signal-count" style="background:rgba(255,255,255,0.25);padding:1px 8px;border-radius:10px;font-weight:600;font-size:12px;flex-shrink:0;">0</span>',
      '<span class="cfa-signal-detail" id="cfa-signal-detail" style="font-size:11px;color:rgba(255,255,255,0.8);flex-shrink:0;display:none;"></span>',
      '<button class="cfa-signal-close" style="background:none;border:none;color:rgba(255,255,255,0.7);font-size:16px;cursor:pointer;padding:0 2px;line-height:1;flex-shrink:0;" title="关闭">&times;</button>',
    ].join('');
    container.appendChild(signalBarEl);

    // 右栏关闭
    signalBarEl.querySelector('.cfa-signal-close').addEventListener('click', function(e) {
      e.stopPropagation();
      signalBarEl.style.display = 'none';
      sessionStorage.setItem('cfa_signal_bar_closed', '1');
    });

    // 右栏拖动（联动容器）
    (function setupSignalDrag(el) {
      var isDragging = false, startX, startY, startLeft, startTop;
      el.addEventListener('mousedown', function(e) {
        if (e.target.closest('.cfa-signal-close')) return;
        isDragging = true;
        startX = e.clientX; startY = e.clientY;
        var rect = container.getBoundingClientRect();
        startLeft = rect.left; startTop = rect.top;
        container.style.transform = 'none';
        e.preventDefault();
      });
      document.addEventListener('mousemove', function(e) {
        if (!isDragging) return;
        container.style.left = (startLeft + e.clientX - startX) + 'px';
        container.style.top = (startTop + e.clientY - startY) + 'px';
      });
      document.addEventListener('mouseup', function() { isDragging = false; });
    })(signalBarEl);

    // ── 左下角浮动按钮（审批关闭后显示） ──
    badgeEl = document.createElement('div');
    badgeEl.id = 'cfa-approval-badge';
    badgeEl.style.cssText = [
      'position:fixed;bottom:24px;right:24px;z-index:99998;',
      'width:48px;height:48px;border-radius:50%;',
      'background:linear-gradient(135deg,#f4212e 0%,#d41a25 100%);',
      'color:#fff;display:none;align-items:center;justify-content:center;',
      'font-size:20px;cursor:pointer;box-shadow:0 4px 16px rgba(244,33,46,0.4);',
      'transition:all 0.2s;font-family:-apple-system,sans-serif;',
    ].join('');
    badgeEl.title = '待审批请求';
    badgeEl.onclick = function() { location.href = APPROVAL_URL; };
    badgeEl.innerHTML = [
      '\u{1F514}',
      '<span id="cfa-badge-num" style="position:absolute;top:-4px;right:-4px;background:#ffd400;color:#000;font-size:11px;font-weight:700;min-width:18px;height:18px;border-radius:9px;display:flex;align-items:center;justify-content:center;padding:0 3px;">0</span>',
    ].join('');
    document.body.appendChild(badgeEl);

    // ── 审批详情弹出卡片 ──
    var toastEl = document.createElement('div');
    toastEl.id = 'cfa-approval-toast';
    toastEl.style.cssText = [
      'position:fixed;bottom:140px;right:20px;z-index:99999;',
      'background:#16202a;color:#e7e9ea;border:1px solid #f4212e;',
      'border-radius:12px;padding:14px;max-width:340px;',
      'display:none;font-family:-apple-system,sans-serif;',
      'box-shadow:0 8px 32px rgba(0,0,0,0.4);',
      'animation:cfa-fade-in 0.3s ease-out;',
    ].join('');
    document.body.appendChild(toastEl);

    // ── 动画样式 ──
    var styleSheet = document.createElement('style');
    styleSheet.textContent = [
      '@keyframes cfa-slide-up {',
      '  from { transform: translateY(20px); opacity: 0; }',
      '  to { transform: translateY(0); opacity: 1; }',
      '}',
      '@keyframes cfa-fade-in {',
      '  from { opacity: 0; transform: translateX(20px); }',
      '  to { opacity: 1; transform: translateX(0); }',
      '}',
      '#cfa-approval-bar:active { cursor:grabbing; }',
      '#cfa-approval-bar.visible { display:flex !important; }',
      '#cfa-approval-badge.visible { display:flex !important; }',
      '#cfa-approval-badge:hover { transform:scale(1.1); box-shadow:0 6px 20px rgba(244,33,46,0.5); }',
      '#cfa-approval-toast.visible { display:block !important; }',
      '#cfa-approval-toast .toast-title { font-weight:600; font-size:14px; margin-bottom:6px; display:flex; align-items:center; gap:6px; }',
      '#cfa-approval-toast .toast-detail { font-size:12px; color:#a0a5aa; margin-bottom:6px; line-height:1.5; }',
      '#cfa-approval-toast .toast-gates { display:flex; gap:4px; flex-wrap:wrap; margin:6px 0; }',
      '#cfa-approval-toast .toast-gate { font-size:11px; padding:2px 6px; border-radius:4px; background:#f4212e22; color:#f4212e; border:1px solid #f4212e44; }',
      '#cfa-approval-toast .toast-hint { font-size:12px; color:#1d9bf0; margin-top:6px; }',
      '#cfa-signal-bar:active { cursor:grabbing; }',
      '#cfa-signal-bar.visible { display:flex !important; }',
      '#cfa-signal-bar .cfa-signal-pulse { animation:cfa-pulse 1.5s ease-in-out; }',
      '@keyframes cfa-pulse {',
      '  0% { transform:scale(1); }',
      '  50% { transform:scale(1.15); }',
      '  100% { transform:scale(1); }',
      '}',
      /* 空闲指示器：两个通知都隐藏时显示一颗心跳小点 */
      '#cfa-idle-dot { display:block; }',
      '#cfa-idle-dot .dot { width:8px;height:8px;border-radius:50%;background:#22c55e;display:block;animation:cfa-idle-pulse 2s ease-in-out infinite; }',
      '@keyframes cfa-idle-pulse { 0%,100%{opacity:0.4;transform:scale(0.8)} 50%{opacity:1;transform:scale(1.2)} }',
    ].join('\n');
    document.head.appendChild(styleSheet);
  }

  function translateOp(op) {
    return OP_MAP[op] || op;
  }

  function showToast(items) {
    var toast = document.getElementById('cfa-approval-toast');
    if (!toast || items.length === 0) return;
    var first = items[0];
    var gates = (first.missing_gates || []).map(function(g) {
      return '<span class="toast-gate">' + (GATE_MAP[g] || g) + '</span>';
    }).join('');
    toast.innerHTML = [
      '<div class="toast-title">\u{1F512} ' + translateOp(first.operation) + '申请</div>',
      '<div class="toast-detail">',
      '<strong>请求ID:</strong> ' + first.request_id + '<br>',
      '<strong>操作目标:</strong> ' + first.target + '<br>',
      '<strong>操作类型:</strong> ' + translateOp(first.operation),
      '</div>',
      '<div class="toast-gates">' + gates + '</div>',
      '<div class="toast-hint">\u{1F4A1} 点击"前往审批"在审批中心操作，或在对话框回复"允许"/"拒绝"</div>',
    ].join('');
    toast.classList.add('visible');
    setTimeout(function() { toast.classList.remove('visible'); }, 8000);
  }

  // ── 轮询审批待办 ──
  async function pollPending() {
    try {
      var r = await fetch(API + '/api/approve/pending', { cache: 'no-store' });
      if (!r.ok) return;
      var d = await r.json();
      var items = d.pending || [];
      var count = items.length;

      var bar = notificationEl;
      var badge = badgeEl;
      var barCount = document.getElementById('cfa-bar-count');
      var badgeNum = document.getElementById('cfa-badge-num');

      // badge 始终反映待审批数
      if (badgeNum) badgeNum.textContent = count;
      if (barCount) barCount.textContent = count;
      var textSpan = bar.querySelector('.cfa-text');
      var iconSpan = bar.querySelector('.cfa-icon');

      if (count > 0) {
        // 有新审批 → 激活红色样式
        bar.style.background = 'linear-gradient(135deg,rgba(244,33,46,0.65) 0%,rgba(212,26,37,0.65) 100%)';
        bar.style.borderColor = '#f4212e';
        bar.style.boxShadow = '0 2px 12px rgba(244,33,46,0.3)';
        if (textSpan) { textSpan.textContent = '待审批(' + count + ')'; textSpan.style.color = '#fff'; }
        if (iconSpan) iconSpan.textContent = '\u{1F512}';
        bar.style.display = 'flex';
        badge.classList.add('visible');

        if (count > lastCount) {
          // 新审批到达 → 脉冲动画
          bar.style.animation = 'none';
          setTimeout(function() { bar.style.animation = 'cfa-pulse 1.5s ease-in-out'; }, 10);
          showToast(items);
        }
      } else {
        // 无待审批 → 灰色静默样式，始终显示
        bar.style.display = 'flex';
        badge.classList.remove('visible');
        bar.style.background = 'linear-gradient(135deg,rgba(80,80,80,0.30) 0%,rgba(60,60,60,0.30) 100%)';
        bar.style.borderColor = 'rgba(200,200,200,0.2)';
        bar.style.boxShadow = '0 2px 8px rgba(0,0,0,0.1)';
        if (textSpan) { textSpan.textContent = '审批通知'; textSpan.style.color = 'rgba(255,255,255,0.6)'; }
        if (iconSpan) iconSpan.textContent = '\u{1F512}';
        sessionStorage.removeItem('cfa_approval_bar_closed');
        var toast = document.getElementById('cfa-approval-toast');
        if (toast) toast.classList.remove('visible');
      }
      lastCount = count;
      updateIdleDot();
    } catch(e) {
      // 静默
    }
  }

  // ── 轮询裁决信号 ──
  var _lastSigSeq = 0;  // 用seq字段（递增数字）代替字符串ts比较

  async function pollSignals() {
    try {
      var r = await fetch(API + '/api/rts/signal-log?limit=5', { cache: 'no-store' });
      if (!r.ok) return;
      var signals = await r.json();
      if (!signals || signals.length === 0) {
        // 无信号，降级显示静默态
        signalBarEl.style.display = 'none';
        return;
      }

      // 找到seq最大的信号（最新裁决）
      var latest = null;
      var latestSeq = 0;
      var highCount = 0;
      for (var i = 0; i < signals.length; i++) {
        var s = signals[i];
        if (s && s.data) {
          var seq = s.seq || 0;
          if (seq > latestSeq) {
            latestSeq = seq;
            latest = s;
          }
          var sScore = s.data.final_score || s.data.score || 0;
          if (sScore > 0.6) highCount++;
        }
      }

      if (!latest) {
        signalBarEl.style.display = 'none';
        return;
      }

      var barClosed = sessionStorage.getItem('cfa_signal_bar_closed') === '1';
      var countEl = document.getElementById('cfa-signal-count');
      var detailEl = document.getElementById('cfa-signal-detail');

      // 有新信号：seq > 上次记录的seq
      if (latestSeq > _lastSigSeq && latest.data && !barClosed) {
        var data = latest.data;
        var direction = data.direction || 'BUY';
        var symbol = data.symbol || '';
        var score = data.final_score || data.score || 0;
        var color = direction === 'BUY' ? '#ff6b6b' : '#4ecdc4';

        // 更新信号栏内容
        var textSpan = signalBarEl.querySelector('.cfa-text');
        if (textSpan) {
          textSpan.textContent = (direction === 'BUY' ? '\u{1F7E5} BUY ' : '\u{1F7E6} SELL ') + (symbol || '');
          textSpan.style.color = color;
        }
        if (detailEl) {
          detailEl.textContent = '评分 ' + score.toFixed(2);
          detailEl.style.color = color;
          detailEl.style.display = 'inline';
        }
        if (countEl) {
          countEl.textContent = highCount > 1 ? highCount : 1;
          countEl.style.background = 'rgba(255,255,255,0.25)';
        }
        signalBarEl.style.display = 'flex';
        signalBarEl.style.borderColor = color;
        signalBarEl.style.boxShadow = '0 2px 12px ' + (direction === 'BUY' ? 'rgba(255,107,107,0.4)' : 'rgba(78,205,196,0.4)');

        // 脉冲动画
        signalBarEl.style.animation = 'none';
        setTimeout(function() { signalBarEl.style.animation = 'cfa-pulse 1.5s ease-in-out'; }, 10);

        // 10秒后自动隐藏
        clearTimeout(signalBarEl._hideTimer);
        signalBarEl._hideTimer = setTimeout(function() {
          if (!sessionStorage.getItem('cfa_signal_bar_closed')) {
            signalBarEl.style.display = 'none';
          }
        }, 10000);

        _lastSigSeq = latestSeq;
      } else {
        // 无新信号，显示信号计数但不突出
        if (countEl) countEl.textContent = highCount || Math.min(signals.length, 9);
        // 首次加载时有信号则显示（_lastSigSeq=0且latestSeq>0时走上面分支，这里仅处理重复轮询）
        if (signalBarEl.style.display !== 'flex' && !barClosed && _lastSigSeq > 0) {
          var ts2 = signalBarEl.querySelector('.cfa-text');
          if (ts2) ts2.textContent = '裁决信号(' + highCount + ')';
          signalBarEl.style.display = 'flex';
        }
      }
    } catch(e) {
      // 静默失败
      signalBarEl.style.display = 'none';
    }
    updateIdleDot();
  }

  // ── 空闲指示器：两个通知都隐藏时显示心跳小点 ──
  function updateIdleDot() {
    var dot = document.getElementById('cfa-idle-dot');
    if (!dot) return;
    var ap = document.getElementById('cfa-approval-bar');
    var sg = document.getElementById('cfa-signal-bar');
    var apVisible = ap && getComputedStyle(ap).display !== 'none';
    var sgVisible = sg && getComputedStyle(sg).display !== 'none';
    dot.style.display = (apVisible || sgVisible) ? 'none' : 'flex';
  }

  // ── GUI连接状态管理 ──
  var _guiSessionId = null;
  var _guiHbTimer = null;

  function guiConnect() {
    fetch('/api/gui/connect', {method:'POST', cache:'no-store'})
      .then(function(r){return r.json();})
      .then(function(d){
        if (d.status === 'ok') {
          _guiSessionId = d.session_id;
          // 启动心跳（每30秒）
          _guiHbTimer = setInterval(function(){
            fetch('/api/gui/heartbeat', {method:'POST', cache:'no-store'}).catch(function(){});
          }, 30000);
        }
      })
      .catch(function(){});
  }

  function guiDisconnect() {
    if (_guiHbTimer) { clearInterval(_guiHbTimer); _guiHbTimer = null; }
    fetch('/api/gui/disconnect', {method:'POST', cache:'no-store'}).catch(function(){});
  }

  // ── 初始化 ──
  function init() {
    createUI();
    // GUI连接注册
    guiConnect();

    // 审批轮询
    pollPending();
    pollTimer = setInterval(pollPending, POLL_INTERVAL);
    // 信号轮询
    pollSignals();
    signalPollTimer = setInterval(pollSignals, SIGNAL_POLL_INTERVAL);

    // 页面可见性
    document.addEventListener('visibilitychange', function() {
      if (document.hidden) {
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
        if (signalPollTimer) { clearInterval(signalPollTimer); signalPollTimer = null; }
      } else {
        pollPending();
        pollTimer = setInterval(pollPending, POLL_INTERVAL);
        pollSignals();
        signalPollTimer = setInterval(pollSignals, SIGNAL_POLL_INTERVAL);
      }
    });

    // 页面关闭时断开GUI连接
    window.addEventListener('beforeunload', function() {
      // 同步断开（使用navigator.sendBeacon确保送达）
      if (_guiSessionId) {
        try { navigator.sendBeacon('/api/gui/disconnect', ''); } catch(e) {}
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
