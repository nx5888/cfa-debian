# 盘古控制台自动化测试闭环

> **技能 ID**: `pangu_visual_test`
> **脚本**: `_memory_/tools/_test_pangu_visual.py`
> **依赖**: Playwright >= 1.40, Umi-OCR (可选)
> **触发**: 修复完成后、提交前、每日巡检

---

## 产品描述

**自动化测试闭环** — 内置浏览器引擎 + OCR 文字识别，自动打开页面截图、识别界面内容、验证功能是否符合预期。修复完成后自动跑一遍视觉回归确认无新异常，形成编码→验证→确认的自动化闭环。不是单元测试，是端到端的真实浏览器验证。

---

## 快速使用

```bash
# 全量测试（11个TAB，约60秒）
python _memory_/deps_tools/python/python.exe _memory_/tools/_test_pangu_visual.py

# 单TAB快速验证（修复后确认，约5秒）
python _memory_/deps_tools/python/python.exe _memory_/tools/_test_pangu_visual.py --tab enforcement

# 创建基线截图（首次使用或重置标准）
python _memory_/deps_tools/python/python.exe _memory_/tools/_test_pangu_visual.py --baseline
```

---

## 测试覆盖

| TAB | 验证内容 |
|-----|---------|
| 系统概览 | 连接状态、运行模式、CPU/内存/模块 |
| 盘古对话 | 聊天输入框、发送按钮 |
| 授权与白名单 | 白名单列表、认证状态 |
| 子进程管理 | 进程列表、PID显示 |
| 自动修复 | 修复引擎、自愈状态 |
| 性能监控 | 性能指标、均值/峰值 |
| 盘古执法 | G-E1~G-E7 闸门状态 |
| 运行模式 | 模式切换按钮 |
| 安全管理 | 安全配置项 |
| 黑客攻防 | 蜜罐状态、攻击/防御 |
| 股票量化 | 股票列表、Pipeline状态 |

---

## 工作流程

```
修复代码完成
    ↓
python _test_pangu_visual.py
    ↓
Playwright 启动 headless Chromium
    ├── 打开 http://localhost:8899/agent.html
    ├── 逐个点击 11 个 TAB 按钮
    ├── 等待内容加载（1秒/TAB）
    ├── 提取页面文字 → 验证关键词
    ├── 全页截图 → _cache/test_screenshots/pangu/
    └── Umi-OCR 中文识别（可选，Umi-OCR安装时启用）
    ↓
结果判断
    ├── ALL PASS → WriteIntent 审计 → 允许提交
    └── FAIL → 输出失败TAB和缺失关键词 → 阻断提交
```

---

## 结果解读

### PASS 示例
```
[OK] 盘古执法: 4 checks, 0 failed
```
所有检查通过，该TAB功能正常。

### FAIL 示例
```
[FAIL] 自动修复: 4 checks, 1 failed
  - 自动修复: 关键词验证: found=['修复'] missing=['自愈']
```
`自愈` 关键词未在页面中找到 → 可能是页面文字变了，或该TAB渲染异常。

---

## 集成门控

已集成到 CFA 铁律体系：
- **AGENTS_L0_DEV.md** 第6步（验证）强制执行
- **HOT_CACHE.md** 技能索引可被发现
- **WriteIntent 审计** 每次运行自动记录
- 修复完成 → 跑测试 → 全绿才提交

---

## 依赖安装

```bash
# Playwright（必需）
_memory_/deps_tools/python/python.exe -m pip install playwright
_memory_/deps_tools/python/python.exe -m playwright install chromium

# Umi-OCR（可选，增强中文识别）
# 下载: https://github.com/hiroi-sora/Umi-OCR
# 解压到: D:\workspace\Umi-OCR-main\
```

---

## 关键教训

1. **先跑测试再提交** — agent.html 一天坏 8 次的教训
2. **关键词宽松匹配** — 页面文字可能随时变化，用最稳定的词
3. **OCR 是增强，不是必需** — DOM 文本提取已覆盖大部分场景
4. **headless 模式稳定** — 不依赖用户是否开了 CDP 浏览器
