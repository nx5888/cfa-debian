# CFA 盘古控制台全面修复经验 — TAB串页/数据闪烁/JS静默崩溃/Webhook失效

> **归档时间**: 2026-06-09 05:30
> **重要性**: critical
> **标签**: TAB串页, 数据闪烁, JS静默崩溃, RTS, 原始技术信号, catch, 空错误捕获, 盘古控制台
> **摘要**: 盘古控制台整体慢、TAB串页、数据闪烁三大症状根因全部浮出。最致命的 Bug 是一个被空 catch 吞掉的 ageSec ReferenceError。

---

## 症状链

用户观察到三个症状：

1. **原始技术信号 列表显示"加载中..."**：后台 API 返回18条数据，前端就是渲染不出来
2. **整个盘古控制台所有TAB数据响应慢**：切换任意TAB都有延迟
3. **RTS服务状态闪烁**：切tab后状态从"运行中"变回"已停止"

## 根因分析

### 致命根因：空 catch(e) {} 吞掉 ReferenceError

```javascript
async function loadDualSignals() {
    try {
        var raw = await fetch('/api/rts/raw-signals');
        ...
        var rawPop = '... age=' + ageSec + 's</span>';  // ageSec 已被删除！
        ...
    } catch(e) {}  // 空的！错误被静默吞掉
}
```

- ageSec 变量被删除后，第2900行悬停弹窗代码还在引用它
- JS 抛出 ReferenceError: ageSec is not defined
- 被空 catch(e) {} 吃掉 -> 不报错、不打印、不更新DOM
- 页面永远停在"加载中..."

### 全局影响：一个崩溃的定时器拖慢所有TAB

```javascript
setInterval(loadDualSignals, 15000);  // 页面加载时就启动，全局有效
```

- loadDualSignals() 每隔15秒崩溃一次 -> JS单线程被阻塞
- _timer = setInterval(loadAll, 5000) 全局定时器排队等待
- 所有依赖 loadAll 的TAB数据（概览、进程、性能等）都被延迟
- **一个函数崩溃 -> 整个控制台都慢**

### TAB串页根因：HTML div 失衡

发现3处 div 未正确关闭：

1. **tab-security L608**：一行开2个div（card+grid），只关1个。导致hacking/enforcement/quant全部嵌套在security内部
2. **tab-enforcement L793/801-803**：enforceStatus div未关闭 + 多余div标签
3. **tab-quant L853**：两个关闭，第二个提前关掉了tab-quant自身

### 状态闪烁根因：Agent ZMQ不可靠 + adapter不同步

- GET /api/rts/toggle 只走Agent ZMQ（超时3秒）
- Agent时通时断 -> 时而返回running，时而fallback到未启动的adapter -> 返回stopped
- 修复：所有RTS端点以本地adapter为主数据源，Agent仅作同步参考

### Webhook从未生效根因：导入不存在的方法

```python
from _wechat_approval import send_wechat_message  # 这个函数不存在！
```

修复：完全重写 _rts_signal_push.py，改用 urllib.request.urlopen 直接HTTP POST到webhook URL

---

## 核心教训

### 教训1：永远不要用空 catch(e) {}
- 至少 catch(e) { console.error(...) }
- 最好在错误时显示fallback内容到页面

### 教训2：JS setInterval 定时器必须管理生命周期
- 无条件全局定时器会拖慢整个页面
- 所有RTS定时器集成到 loadCurrentTab()，TAB切换时自动启停

### 教训3：HTML div 平衡必须工具化验证
- 肉眼很难发现嵌套错误
- 每次修改用Python脚本自动检查全部TAB边界 depth

### 教训4：服务状态必须持久化
- 进程重启后adapter状态丢失
- 写入 _cache/rts_adapter_state.json

### 教训5：API端点必须有fallback
- 单点依赖Agent ZMQ = 单点故障
- 先试Agent，失败立刻fallback到本地adapter

### 教训6：外部依赖导入必须验证
- from xxx import yyy 中yyy不存在=静默失败
- 重写为直接HTTP POST，不依赖不存在的函数

---

## 验证结果

Playwright端到端测试：8/8 PASSED
WriteIntent: seq 24906 hash d02c4bf9fe5b4cd2
