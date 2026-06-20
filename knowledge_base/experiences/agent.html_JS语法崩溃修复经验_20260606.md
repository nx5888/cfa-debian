# agent.html JS语法崩溃修复与抗造经验

> **归档时间**: 2026-06-06 02:00
> **重要性**: critical
> **标签**: agent.html, JS语法, 括号平衡, loadTokens, Tab隔离, 黄金副本
> **摘要**: 盘古控制台TAB反复崩溃的根因定位方法论：括号平衡扫描→逐函数闭合检查→精准修复。最终在loadTokens中找到缺失2个`}`。

---

## 根因

`loadTokens()` 函数中 `for` 循环和 `if(answer)` 块各缺一个 `}`，导致整个 `<script>` 块括号不平衡（572/570）。浏览器在解析阶段报语法错，块内所有函数（包括 `loadCurrentTab`、`quickCmd`、全部 TAB 函数）均未定义。

## 诊断方法

### 步骤1：括号平衡快速扫描
```python
opens = js.count('{')
closes = js.count('}')
diff = opens - closes  # 非0 = 有语法错
```

### 步骤2：逐函数闭合检查
```python
for func in re.finditer(r'function\s+(\w+)\s*\([^)]*\)\s*\{', js):
    depth = 1
    for i in range(func.end(), len(js)):
        if js[i] == '{': depth += 1
        elif js[i] == '}': depth -= 1
        if depth == 0: break
    if depth > 0: print(func.group(1), 'depth=%d NEVER CLOSED' % depth)
```

### 步骤3：精准修复
找到未闭合函数后，根据缺失深度补对应的 `}`。

## 防护措施

1. **try-catch 在 loadCurrentTab**：单TAB崩了不伤全局
2. **黄金副本自愈**：整页崩了30秒恢复

## 教训

- 改 JS 后用诊断脚本验证括号平衡，不要凭肉眼
- Edit 工具改中文文件容易产生缩进/括号偏移
- 任何时候改 agent.html 前先备份
