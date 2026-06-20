# CFA agent.html 修复技法全集——Edit工具陷阱/div差量/brace平衡

> **归档时间**: 2026-06-07
> **重要性**: critical
> **标签**: agent.html, Edit工具, div修复, brace修复, 诊断口诀, 文件恢复
> **摘要**: agent.html 遇到的三大类结构损坏及其精准修复方法，形成可复用的诊断体系

---

## 一、Edit工具陷阱——UTF-8中文文件使用Edit必崩溃

### 现象
- `_gui_server.py` 第33行插入一行import，Edit工具返回后文件丢失了~100行全局定义（`app`/`logger`/`MEMORY_DIR`/`DEFAULT_PORT`全部消失）
- 服务器无法启动：`NameError: name 'app' is not defined`

### 根因
Edit工具的 `oldString→newString` 替换机制在处理包含中文/emoji/多字节字符的文件时，内部编码转换导致行边界错乱，替换范围超出预期。

### 修复
1. `git show b6bf7917:tools/_gui_server.py` → 恢复原始文件
2. 用 Python 脚本精准插入（`str.replace` + `write_text`），而非 Edit 工具
3. 从 b6bf7917 恢复后补回了丢失的全部全局变量

### 铁律
**所有中文文件操作必须用 `_memory_/tools/_cfa_write.py` 代理，或直接用 Python 脚本读写，绝不使用 Edit 工具。**

---

## 二、HTML div 差量诊断——逐TAB逐行闭合扫描

### 现象
盘古控制台量化TAB与其他TAB串位，HTML结构塌陷。

### 诊断方法
```python
# 对每个 TAB 独立统计 <div 和 </div> 数量
tab_ids = ["tab-overview", ..., "tab-quant"]
for tab_id in tab_ids:
    section = html[start:next_start]
    section_no_js = re.sub(r'<script[^>]*>.*?</script>', '', section, flags=re.DOTALL)
    opens = section_no_js.count("<div")
    closes = section_no_js.count("</div>")
```

### 发现
- 量化TAB：232 open / 237 close = 5个多余 `</div>`
- 位置：行861（提前关闭tab-quant）+ 行887-889（4个多余闭合）

### 修复
- 删除行861的孤立 `</div>`
- 行887-889从 `</div></div>` + `</div>` + `</div>` 改为 `</div>` + `</div>`
- 最终：341/341 全文件div平衡

---

## 三、JavaScript brace 平衡——逐函数闭合扫描

### 现象
量化TAB的 `loadDualSignals()` 函数缺失闭合大括号，导致整个script块语法错误

### 诊断口诀
```
js.count('{') − js.count('}')
→ 按script块分割
→ 逐函数扫描每个function的{和}
→ 精准定位失配函数
→ 补}
```

### 发现
`loadDualSignals()` 中第10行：
```javascript
} catch(e) {} {    // ← 最后一个 { 开了从未关闭的块
```
改为 `} catch(e) {}` 后全文件 brace 905/905 平衡。

### 关键代码
```python
funcs = re.findall(r'(async\s+)?function\s+(\w+)[^{]*\{', s)
# 按函数边界统计括号平衡
```

---

## 四、双函数覆盖陷阱——JS/JSON/Python 同名定义静默覆盖

### Python: startup_event 合并
`_gui_server.py` 第309行和6341行各有一个 `async def startup_event()`。第二个覆盖第一个。第一个负责 `agent_client.connect()`，第二个负责懒同步。合并为单个。

### JS: loadPerf() 双份
agent.html 第1239行和1538行各有一个 `loadPerf()`。JS 使用最后定义，不影响功能但浪费代码。

### Python: self._enforcement = None
`cfa_agent.py` 第780行 `self._enforcement = None`，后续条件 `if self._enforcement` 永远False。整个执法循环从未运行。改为 `True`。

### 诊断口诀
```
grep "def function_name" → 找到所有定义 → 检查是否同名 → 合并或删除
```

---

## 五、恢复策略总结

| 问题类型 | 诊断工具 | 修复方法 |
|----------|----------|----------|
| HTML div串位 | 逐TAB div计数 | 精准删除多余 `</div>` |
| JS brace失衡 | 逐函数{/}扫描 | 定位失配函数→补/删{或} |
| Python文件损坏 | git show <commit> | 恢复→Python脚本精准补丁 |
| 同名函数覆盖 | grep定义计数 | 合并为单个函数 |
| 条件永不成立 | 代码审查 | 初始化值修正 |
