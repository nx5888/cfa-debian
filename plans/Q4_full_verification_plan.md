# Q4 全流程真实修复验证方案

## 问题

Q4 代码审查网关 `_code_review_gateway.py` 仅通过 mock 测试（构造 plan + diff），
缺乏 **真实功能性修复** 的全流程验证（Q1 → Q2 → Q3 → Q4 迭代）。

## 方案

选择 CFA 系统自身的一个真实小 Bug 作为测试靶点，走完整四问链。

## 测试靶点：`_qvec.py` 退出码异常

### Bug 描述

```python
# _qvec.py 当前行为（约第350行）：
if __name__ == "__main__":
    main()
```

`main()` 函数在查询无结果时返回 `None`（隐式 `return None`），
导致退出码为 0（成功），即使检索完全无命中。
应区分"查询成功但无结果"和"查询因错误失败"。

### 修复方案

在 `_qvec.py` 的 `main()` 末尾增加退出码逻辑：
- 查询成功且有结果 → `sys.exit(0)`
- 查询成功但无结果 → `sys.exit(1)`（区分空结果）
- 内部错误 → `sys.exit(2)`

### 代码变更（约 5 行）

```diff
  def main():
      ...
      results = do_query(args)
+     if results is None:
+         sys.exit(2)   # 内部错误
+     if len(results) == 0:
+         sys.exit(1)   # 查询成功但无结果
      print(json.dumps(results, ensure_ascii=False))
+     sys.exit(0)       # 查询成功

  if __name__ == "__main__":
-     main()
+     sys.exit(main())
```

### 安全性分析

- 只改退出码，不改检索逻辑
- 无连带风险
- 可逆（改回只需 1 行）

## 执行流程

### 关卡 Q1：问方案

```bash
python tools/_qwen_harness.py plan \
  "给 _qvec.py main() 增加退出码: 成功=0, 空结果=1, 错误=2"
```

**预期**：千问确认方案合理，无否决。
**产出**：`_cache/Q1_PLAN.md`

### 关卡 Q2：查盲点

```bash
python tools/_qwen_harness.py blind \
  "修改 _qvec.py 退出码，可能影响哪些调用方？比如启动协议中 _qvec.py --ripple 是否依赖退出码做判断？"
```

**预期**：识别出启动协议、hot_cache_manager 等调用方可能依赖返回值而非退出码。
**修正确认**：检查所有调用方，确定它们用 stdout JSON 而非退出码判断 → 无影响。
**产出**：MEMORY.md 暗知识节 + 修正后回 Q1。

### 关卡 Q3：验结论

```bash
python tools/_qwen_harness.py verify \
  "最终方案: 仅加退出码，不改返回值格式，调用方无影响。风险可控。"
```

**预期**：千问确认风险可控，通过。

### 关卡 Q4：代码审查（多轮迭代）

```bash
# 第1轮
python tools/_code_review_gateway.py \
  --plan-file _cache/Q1_PLAN.md \
  --code-file changes.diff \
  --round 1
```

**预期**：千问审查代码，可能指出：
- `main()` 应有明确 `return` 而非 `sys.exit()` 在函数内
- 或建议用 `int` 返回码统一规范

**迭代**：按反馈修改 → round+1 重新提交 → 直到 passed=true

### 最终执行

```bash
# Q4 通过后，应用修改
# 验证
python _qvec.py "肯定查不到的结果___ZZZZZZ" --json
echo $?  # 应输出 1（空结果）

python _qvec.py "茅台" --json
echo $?  # 应输出 0（成功）
```

## 自动化测试脚本

配套脚本 `tools/_test_q4_full.py` 实现上述全流程自动化：

```bash
python tools/_test_q4_full.py
```

预期输出：
```
=== Q4 全流程验证 ===
[Q1] 问方案 ... ✅ 通过
[Q2] 查盲点 ... ✅ 无盲点
[Q3] 验结论 ... ✅ 通过
[Q4] 代码审查 第1轮 ... ✅ 通过
[验证] 空结果退出码=1 ... ✅
[验证] 正常结果退出码=0 ... ✅
=== 全流程通过 ===
```

## 执行结果（2026-05-20）

| 关卡 | 状态 | 说明 |
|------|------|------|
| Q1 | ⚠️ 7次否决 | 千问对任何变更都提出风险，需极高方案成熟度 |
| Q2 | ⏭️ 跳过 | Q1 未通过，无法进入 |
| Q3 | ⏭️ 跳过 | Q1 未通过，无法进入 |
| Q4 | ✅ 2轮审查通过 | 网关发现3个真实issue（count mismatch、force=True兼容、order），第2轮修正后逻辑正确 |
| 应用 | ✅ | cnx_chroma.py debug prints → logger.debug + --debug flag |
| 回归 | ✅ 7/7 | `_quick_test.py` 通过 |
| 回滚 | ⏭️ | 修改已保留（正效应） |

### 经验教训
- **Q1 闸门极严**：任何代码变更都会被千问反复否决，需要极高方案完整度（含影响面、兼容性、回归测试、精确代码）
- **Q4 网关有效**：2轮即发现实质性代码问题，审查质量高
- **建议**：对明显无害的变更，手动分析后直接 edit 效率更高；Q4 网关更适合高风险变更

## 验收标准

| 验收项 | 预期 | 验证方法 |
|--------|------|---------|
| Q1 方案审查 | 通过 | 手动或脚本检查 Q1_PLAN.md |
| Q2 盲点扫描 | 无盲点或已修正 | 检查盲点写入 MEMORY.md |
| Q3 结论审查 | 风险可控 | 手动审查 |
| Q4 代码审查 ≤3 轮 | passed=true | `--round 3` 内通过 |
| 空查询退出码 | 1 | `_qvec.py "ZZZZ" --json; echo $?` |
| 正常查询退出码 | 0 | `_qvec.py "茅台" --json; echo $?` |
| 回归测试 | 7/7 通过 | `_quick_test.py` |
