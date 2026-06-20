# 对比 v9.8 vs 当前版本的 indicators.py detect_signals 函数
import sys

v98_path = r"D:\workspace\rts-monitor_Dev\RTS最终开发源码和构建包稳定版v9.8\indicators.py"
cur_path = r"D:\workspace\RTS-reference\rts-monitor\indicators.py"

def read_detect_signals(path):
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    start = end = None
    for i, line in enumerate(lines):
        if line.strip().startswith("def detect_signals"):
            start = i
        if start is not None and i > start and line.strip() == "" and i - start > 5:
            # find the next def at same level
            pass
        if start is not None and i > start and line.strip().startswith("def ") and not line.strip().startswith("def _"):
            end = i
            break
    if end is None:
        end = len(lines)
    # find the return statement
    for i in range(start or 0, len(lines)):
        if lines[i].strip().startswith("def "):
            end = i
            break
    return "".join(lines[start:end])

v98 = read_detect_signals(v98_path)
cur = read_detect_signals(cur_path)

print("=" * 60)
print("v9.8 detect_signals 行数:", len(v98.splitlines()))
print("当前 detect_signals 行数:", len(cur.splitlines()))
print()
print("v9.8 中 unique line 数:", len(set(v98.splitlines())))
print("当前 中 unique line 数:", len(set(cur.splitlines())))

# Look for max_bars in both
for label, content in [("v9.8", v98), ("当前", cur)]:
    if "max_bars" in content or "截断" in content or "filterConfirmed" in content:
        print(f"\n{label} 中含 max_bars/截断/filterConfirmed:")
        for i, line in enumerate(content.splitlines()):
            if "max_bars" in line or "截断" in line or "filterConfirmed" in line or "收盘确认" in line or "_confirmed" in line:
                print(f"  L{i}: {line.strip()}")
