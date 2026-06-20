#!/usr/bin/env python3
"""从零重建 agent-enforcement.html"""
import sys
sys.path.insert(0, 'tools')
import _cfa_write

content = """<script>

// === 执法门 tab ===

async function loadEnforcement() {

    const labels = {

        'G-E1': '\u7f16\u7801\u5b8c\u6574\u6027 \u2014 \u5168\u91cfmd/json/html\u6587\u4ef6UTF-8\u626b\u63cf\uff0c\u53d1\u73b0\u635f\u574f\u81ea\u52a8git checkout\u6062\u590d',

        'G-E2': 'Git\u81ea\u52a8\u63d0\u4ea4 \u2014 \u68c0\u6d4b\u5230\u6e90\u6587\u4ef6\u6539\u52a8\u81ea\u52a8add+commit\uff0c\u9632\u6b62\u7f16\u7801\u707e\u96be\u65f6\u65e0\u7248\u672c\u53ef\u56de\u6eda',

        'G-E3': 'WriteIntent\u9a8c\u8bc1 \u2014 \u68c0\u67e5AI\u5b8c\u6210\u4efb\u52a1\u524d\u662f\u5426\u5199\u5165\u5ba1\u8ba1\u8bb0\u5f55\uff0c\u672a\u9a8c\u8bc1\u5219\u5728hacking tab\u7ea2\u8272\u6807\u8bc6',

        'G-E4': '\u95f8\u95e8\u9501\u72b6\u6001 \u2014 \u7ea2\u7ebf\u7b7e\u540d+\u542f\u52a8\u534f\u8bae\u6821\u9a8c\uff0c\u4e0d\u901a\u8fc7\u5219\u9501\u5b9a\u7cfb\u7edf\u963b\u6b62\u6240\u6709\u64cd\u4f5c',

        'G-E5': '\u5907\u4efd\u65b0\u9c9c\u5ea6 \u2014 \u68c0\u67e510\u5206\u949f\u6838\u5fc3\u5feb\u7167\u662f\u5426\u8fc7\u671f\uff0c\u8d85\u65f6\u5219\u544a\u8b66',

        'G-E6': 'AI\u4fe1\u7528\u8bc4\u5206 \u2014 \u6ee1\u5206100\uff0c\u6bcf\u6b21\u8fdd\u89c4\u6263\u520610-20\u5206\uff0c\u4f4e\u4e8e60\u544a\u8b66\uff0c\u4f4e\u4e8e30\u963b\u65ad\u5199\u64cd\u4f5c\u3002\u6bcf\u5c0f\u65f6\u81ea\u52a8\u6062\u590d+1\u5206',

        'G-E7': '\u77e5\u8bc6\u5f52\u6863 \u2014 \u4e8b\u4ef6\u9a71\u52a8\uff1a\u68c0\u6d4b\u6700\u8fd110\u6b21commit\u7684\u6587\u4ef6\u53d8\u66f4\u71b5\uff0c\u22643=L1\u63d0\u9192/4~10=L2\u8b66\u544a/11~30=L3\u9650\u5236/>30=L4\u7194\u65ad',

    };

    try {

        const data = await fetchWithTimeout('/api/enforcement/status', 5000) || {};

        let html = '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:8px;">';

        for (const [gate, detail] of Object.entries(data.details || {})) {

            const ok = detail.ok;

            const bg = ok ? '#e8f5e9' : '#ffebee';

            const bc = ok ? '#c8e6c9' : '#ffcdd2';

            const cs = ok ? '#4caf50' : '#e53935';

            html += '<div style="background:' + bg + ';border:1px solid ' + bc + ';border-radius:8px;padding:10px;">';

            html += '<div style="display:flex;justify-content:space-between;align-items:center;">';

            html += '<span style="font-weight:600;">' + gate + '</span>';

            html += '<span style="font-size:10px;padding:1px 6px;border-radius:10px;background:' + cs + ';color:white;">' + (ok ? '\u6b63\u5e38' : '\u5f02\u5e38') + '</span>';

            html += '</div>';

            html += '<div style="font-size:11px;color:#666;margin-top:4px;line-height:1.4;">' + (labels[gate] || '') + '</div>';

            html += '</div>';

        }

        html += '</div>';

        const summaryBg = data.all_ok ? '#e8f5e9' : '#ffebee';

        const summaryText = data.all_ok ? '\u5168\u90e8\u6b63\u5e38' : ('\u5f02\u5e38: ' + (data.failing_gates||[]).join(', '));

        html += '<div style="margin-top:8px;padding:8px;background:' + summaryBg + ';border-radius:4px;font-weight:600;">' + summaryText + '</div>';

        doc('enforceStatus').innerHTML = html;

    } catch(e) {

        doc('enforceStatus').innerHTML = '<div style="color:#e53935;">\u79bb\u7ebf</div>';

    }

    try {

        const cr = await fetchWithTimeout('/api/rts/credit', 3000) || {};

        const score = cr.score || 0;

        const level = cr.level || 'unknown';

        const lvlMap = {blocked:'\u5df2\u963b\u65ad', warning:'\u8b66\u544a', normal:'\u6b63\u5e38'};

        const levelColor = level === 'blocked' ? '#e53935' : (level === 'warning' ? '#f57c00' : '#4caf50');

        let html = '<div style="display:flex;align-items:center;gap:12px;">';

        html += '<div style="font-size:48px;font-weight:bold;color:' + levelColor + ';">' + score + '</div>';

        html += '<div>';

        html += '<div style="font-size:14px;font-weight:600;color:' + levelColor + ';">' + (lvlMap[level]||level) + '</div>';

        html += '<div style="font-size:11px;color:#888;">\u8fd120\u6b21\u8fdd\u89c4: ' + (cr.recent_penalties||0) + '\u6b21</div>';

        html += '<div style="font-size:11px;color:#888;">\u5199\u6743\u9650: ' + (cr.can_write ? '\u6b63\u5e38' : '\u5df2\u963b\u65ad') + '</div>';

        html += '</div></div>';

        doc('creditDisplay').innerHTML = html;

    } catch(e) {

        doc('creditDisplay').innerHTML = '<div style="color:#e53935;">\u79bb\u7ebf</div>';

    }

    // \u95e8\u63a7\u94fe\u4e00\u81f4\u6027\u81ea\u68c0
    loadGateChainHealth();

}


async function autoRecover() {

    doc('enforceStatus').innerHTML = '<div class="empty-msg">\u81ea\u6062\u590d\u4e2d...</div>';

    try {

        const data = await fetchWithTimeout('/api/enforcement/recover', 10000) || {};

        const rec = data.recovered || [];

        const fail = (data.final_status||{}).failing_gates || [];

        // \u6309\u7ed3\u679c\u5206\u7c7b
        let recovered = [], skipped = [], errors = [];

        for (const r of rec) {
            if (r.action === 'skip' || r.action === 'commit-skip') skipped.push(r);
            else if (r.error) errors.push(r);
            else recovered.push(r);
        }

        let html = '<div style="padding:8px;">';

        if (recovered.length) {
            html += '<div style="color:#2e7d32;font-weight:600;margin-bottom:6px;">[OK] \u5df2\u6062\u590d: ' + recovered.map(r => r.gate).join(', ') + '</div>';
        }

        if (skipped.length) {
            html += '<div style="color:#f57c00;font-weight:600;margin-bottom:6px;">[WARN] \u65e0\u9700\u6062\u590d: ' + skipped.map(r => r.gate + '(' + (r.reason||'') + ')').join(', ') + '</div>';
        }

        if (errors.length) {
            html += '<div style="color:#e53935;font-weight:600;margin-bottom:6px;">[FAIL] \u6062\u590d\u5931\u8d25: ' + errors.map(r => r.gate + '(' + (r.error||'') + ')').join(', ') + '</div>';
        }

        if (fail.length) {
            html += '<div style="color:#e53935;font-weight:600;margin-bottom:6px;">[BLOCK] \u4ecd\u672a\u6062\u590d\u7684\u95e8\u63a7: ' + fail.join(', ') + ' &mdash; \u9700\u624b\u52a8\u5904\u7406</div>';
        }

        if (data.all_ok) {
            html += '<div style="color:#2e7d32;font-weight:600;margin-top:6px;">[OK] \u5168\u90e8\u6b63\u5e38</div>';
        }

        html += '</div>';

        doc('enforceStatus').innerHTML = html;

        setTimeout(loadEnforcement, 3000);

    } catch(e) {

        doc('enforceStatus').innerHTML = '<div style="color:#e53935;padding:8px;">\u81ea\u6062\u590d\u51fa\u9519: ' + e.message + '</div>';

        setTimeout(loadEnforcement, 2000);

    }

}


async function resetCredit() {

    if (!confirm('\u786e\u8ba4\u5c06AI\u4fe1\u7528\u5206\u91cd\u7f6e\u4e3a100\uff1f')) return;

    try {

        const d = await fetchWithTimeout('/api/rts/credit/reset', 8000, {method:'POST'});

        if (d.status === 'ok') {

            loadEnforcement();

        } else {

            alert('\u91cd\u7f6e\u5931\u8d25: ' + (d.error||'unknown'));

        }

    } catch(e) {

        alert('\u8bf7\u6c42\u5931\u8d25');

    }

}


// === \u95e8\u63a7\u94fe\u4e00\u81f4\u6027\u81ea\u68c0 ===

async function loadGateChainHealth() {

    try {

        const data = await fetchWithTimeout('/api/enforcement/status', 5000) || {};

        const allOk = data.all_ok;

        const failing = data.failing_gates || [];

        const passing = data.passing_gates || [];

        // \u68c0\u6d4b\u4e0d\u4e00\u81f4\uff1aall_ok=true \u4f46\u5b9e\u9645\u6709\u95e8\u5728failing
        const inconsistent = allOk && failing.length > 0;

        // \u68c0\u6d4b\u91cd\u5927\u6545\u969c\uff1a\u8fc7\u534a\u95e8\u63a7\u5f02\u5e38
        const totalGates = (failing.length + passing.length) || 1;

        const criticalFault = failing.length >= totalGates * 0.5;

        let html = '';

        // allOk \u6307\u793a\u5668
        const dotColor = allOk ? '#4caf50' : '#e53935';

        const dotPulse = allOk ? '' : ' style="animation:pulse 1s infinite;"';

        html += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">';

        html += '<span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:' + dotColor + ';"' + dotPulse + '></span>';

        html += '<span style="font-weight:600;font-size:14px;">' + (allOk ? '[OK] \u95e8\u63a7\u94fe\u6b63\u5e38' : '[FAIL] \u95e8\u63a7\u94fe\u5f02\u5e38') + '</span>';

        // \u65f6\u95f4\u6233
        const ts = data.ts || 0;

        if (ts) {
            const d = new Date(ts * 1000);
            html += '<span style="font-size:10px;color:#999;margin-left:8px;">\u66f4\u65b0: ' + d.toLocaleTimeString() + '</span>';
        }

        html += '</div>';

        // \u4e00\u81f4\u6027\u68c0\u6d4b
        if (inconsistent) {
            html += '<div style="background:#fff3e0;border:1px solid #ffe0b2;border-radius:4px;padding:6px;margin-bottom:6px;font-size:11px;">';
            html += '<span style="font-weight:600;color:#e65100;">[WARN] \u4e00\u81f4\u6027\u8b66\u544a\uff1aall_ok=true \u4f46\u5b58\u5728\u5f02\u5e38\u95e8\u63a7</span>';
            html += '<div style="color:#bf360c;margin-top:2px;">\u5386\u53f2\u6559\u8bad 2026-06-17: G-E1~E7 \u5168\u7ebf\u5d29\u6e83\u4f46\u5168\u90e8\u7eff\u706f -- \u4e0d\u53ef\u5355\u72ec\u4fe1\u4efb all_ok</div>';
            html += '</div>';
        }

        // \u6545\u969c\u5217\u8868
        if (failing.length) {
            html += '<div style="font-size:11px;margin-bottom:4px;">';
            html += '<span style="color:#e53935;font-weight:600;">[FAIL] \u5f02\u5e38: </span>';
            for (const g of failing) {
                const detail = (data.details||{})[g] || {};
                const reason = detail.detail || detail.level || detail.error || '';
                html += '<div style="margin-left:12px;color:#666;">' + g + ': ' + reason.slice(0, 80) + '</div>';
            }
            html += '</div>';
        }

        // \u95e8\u63a7\u5217\u8868
        html += '<div style="display:flex;flex-wrap:wrap;gap:3px;font-size:10px;">';

        for (const [gate, detail] of Object.entries(data.details || {})) {
            const ok = detail.ok;
            const bg = ok ? '#e8f5e9' : '#ffebee';
            const color = ok ? '#2e7d32' : '#c62828';
            html += '<span style="background:' + bg + ';color:' + color + ';padding:1px 5px;border-radius:3px;">' + gate + (ok ? '[OK]' : '[FAIL]') + '</span>';
        }

        html += '</div>';

        // \u64cd\u4f5c\u6309\u94ae
        html += '<div style="margin-top:8px;display:flex;gap:6px;">';

        html += '<button class="action-btn" style="font-size:10px;" onclick="autoRecover()">[Recover] \u81ea\u52a8\u6062\u590d</button>';

        if (!allOk || inconsistent) {
            html += '<button class="action-btn warn" style="font-size:10px;" onclick="pushGateAlert()">[Alert] \u901a\u77e5\u76d8\u53e4</button>';
        }

        html += '</div>';

        doc('gateChainHealth').innerHTML = html;

        // \u91cd\u5927\u6545\u969c\u81ea\u52a8\u63a8\u9001\u76d8\u53e4\uff08\u9650\u6d41\uff1a\u6bcf\u5206\u949f\u6700\u591a\u4e00\u6b21\uff09
        if (criticalFault || inconsistent) {
            const lastFault = sessionStorage.getItem('gateFaultPushed') || '0';
            const now = Date.now();
            if (now - parseInt(lastFault) > 60000) {
                sessionStorage.setItem('gateFaultPushed', String(now));
                try {
                    await fetch('/api/enforcement/push-alert', {method:'POST'});
                } catch(e) {}
            }
        }

    } catch(e) {
        doc('gateChainHealth').innerHTML = '<div style="color:#e53935;font-size:11px;">\u95e8\u63a7\u94fe\u5065\u5eb7\u68c0\u67e5\u79bb\u7ebf</div>';
    }

}


async function pushGateAlert() {

    try {

        const r = await fetchWithTimeout('/api/enforcement/push-alert', 5000, {method:'POST'});

        if (r.success) {
            doc('gateChainHealth').innerHTML += '<div style="color:#2e7d32;font-size:11px;margin-top:4px;">[OK] \u544a\u8b66\u5df2\u63a8\u9001\u76d8\u53e4</div>';
        } else {
            doc('gateChainHealth').innerHTML += '<div style="color:#e53935;font-size:11px;margin-top:4px;">[FAIL] \u63a8\u9001\u5931\u8d25: ' + (r.error||r.message) + '</div>';
        }

    } catch(e) {

        doc('gateChainHealth').innerHTML += '<div style="color:#e53935;font-size:11px;margin-top:4px;">[FAIL] \u63a8\u9001\u8bf7\u6c42\u5931\u8d25</div>';

    }

}


// \u8109\u51b2\u52a8\u753b
const style = document.createElement('style');
style.textContent = '@keyframes pulse { 0%{opacity:1;} 50%{opacity:0.3;} 100%{opacity:1;} }';
document.head.appendChild(style);

</script>

            <div class="card">

                <div class="card-title"><span>\u6267\u6cd5\u72b6\u6001</span></div>

                <div id="enforceStatus"><div class="empty-msg">\u52a0\u8f7d\u4e2d...</div></div>

            </div>

            <div class="card">

                <div class="card-title" style="display:flex;align-items:center;gap:8px;">

                    <span>AI\u4fe1\u7528\u8bc4\u5206</span>

                    <button class="action-btn" style="font-size:10px;padding:2px 8px;" onclick="resetCredit()">\u91cd\u7f6e\u4e3a100</button>

                </div>

                <div id="creditDisplay"><div class="empty-msg">\u52a0\u8f7d\u4e2d...</div></div>

            </div>

            <div class="card" style="display:flex;gap:8px;">

                <button class="action-btn warn" onclick="autoRecover()">\u81ea\u52a8\u6062\u590d</button>

            </div>

            <div class="card">

                <div class="card-title" style="display:flex;align-items:center;gap:8px;">

                    <span>\u95e8\u63a7\u94fe\u5065\u5eb7</span>

                    <span style="font-size:10px;color:#999;font-weight:normal;">\u5b9e\u65f6\u4e00\u81f4\u6027\u81ea\u68c0</span>

                </div>

                <div id="gateChainHealth"><div class="empty-msg">\u52a0\u8f7d\u4e2d...</div></div>

            </div>"""

_cfa_write.cmd_write(['D:\\_memory_\\tools\\dist\\gui\\agent-enforcement.html', content])
