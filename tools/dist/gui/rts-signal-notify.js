/**
 * rts-signal-notify.js — RTS信号推送桌面悬浮窗
 * ==============================================
 * 复用approval-notify.js的定位/拖动/透明度/始终可见模式。
 * 监听ZMQ事件总线 → HIGH信号时弹出悬浮通知。
 */
(function () {
    if (window.__rts_notify_loaded) return;
    window.__rts_notify_loaded = true;

    // 兼容检查：如果集成式双栏通知已加载（window.__cfa_approval_notify__为true），则不重复创建
    if (window.__cfa_approval_notify__) return;

    var container = document.createElement("div");
    container.id = "rts-signal-notify";
    container.style.cssText = "position:fixed;top:20px;right:20px;z-index:99999;min-width:300px;max-width:380px;background:linear-gradient(135deg,#1a1a2e,#16213e);border:1px solid #e94560;border-radius:12px;padding:16px;color:#eee;font-family:Arial;box-shadow:0 8px 32px rgba(233,69,96,0.3);transition:all 0.3s;display:none;";
    document.body.appendChild(container);

    var header = document.createElement("div");
    header.style.cssText = "display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;";
    container.appendChild(header);

    var title = document.createElement("span");
    title.style.cssText = "font-weight:bold;font-size:16px;color:#e94560;";
    title.textContent = "TRADE SIGNAL";
    header.appendChild(title);

    var closeBtn = document.createElement("span");
    closeBtn.style.cssText = "cursor:pointer;font-size:18px;opacity:0.6;";
    closeBtn.textContent = "\u2715";
    closeBtn.onclick = function () { container.style.display = "none"; };
    header.appendChild(closeBtn);

    var body = document.createElement("div");
    body.style.cssText = "font-size:13px;line-height:1.6;";
    container.appendChild(body);

    var timer = null;

    function show(data) {
        var symbol = data.symbol || "?";
        var direction = data.direction || "BUY";
        var score = data.score || 0;
        var memo = data.memo || "";
        var color = direction === "BUY" ? "#e94560" : "#0f3460";
        container.style.borderColor = color;
        container.style.boxShadow = "0 8px 32px " + color.replace(")", ",0.4)").replace("rgb", "rgba");
        title.textContent = direction === "BUY" ? "BUY " + symbol : "SELL " + symbol;
        title.style.color = color;
        body.innerHTML = [
            "<div style='margin:4px 0;'><span style='color:#888;'>Direction:</span> <span style='color:" + color + ";font-weight:bold;'>" + direction + "</span></div>",
            "<div style='margin:4px 0;'><span style='color:#888;'>Score:</span> <span style='font-size:24px;font-weight:bold;color:" + color + ";'>" + score.toFixed(2) + "</span></div>",
            memo ? "<div style='margin:4px 0;color:#999;font-size:11px;'>" + memo + "</div>" : "",
        ].join("");
        container.style.display = "block";
        container.style.animation = "rtsSlideIn 0.3s ease";
        if (timer) clearTimeout(timer);
        timer = setTimeout(function () { container.style.display = "none"; }, 10000);
    }

    var style = document.createElement("style");
    style.textContent = "@keyframes rtsSlideIn { from { transform: translateX(400px); opacity: 0; } to { transform: translateX(0); opacity: 1; } }";
    document.head.appendChild(style);

    container.addEventListener("mousedown", function (e) {
        if (e.target === closeBtn) return;
        var startX = e.clientX, startY = e.clientY;
        var origLeft = container.offsetLeft, origTop = container.offsetTop;
        function onMove(ev) {
            container.style.left = (origLeft + ev.clientX - startX) + "px";
            container.style.top = (origTop + ev.clientY - startY) + "px";
            container.style.right = "auto";
        }
        function onUp() { document.removeEventListener("mousemove", onMove); document.removeEventListener("mouseup", onUp); }
        document.addEventListener("mousemove", onMove);
        document.addEventListener("mouseup", onUp);
    });

    window.addEventListener("rts_signal", function (e) { show(e.detail); });
    if (window._rts_event_source) {
        window._rts_event_source.onmessage = function (e) {
            try { var d = JSON.parse(e.data); if (d.type === "rts_signal_high") show(d.data); } catch (ex) { }
        };
    }
})();
