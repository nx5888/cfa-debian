"""探查 QwenPaw Desktop UI 结构，定位输入框"""
import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import uiautomation as auto
import sys

# 查找 QwenPaw Desktop 主窗口
win = auto.WindowControl(searchDepth=1, Name="QwenPaw Desktop")
if not win.Exists(1):
    print("❌ QwenPaw Desktop 窗口未找到")
    sys.exit(1)

print(f"✅ 找到窗口: {win.Name}")
print(f"   Handle: {win.NativeWindowHandle}")
print(f"   ClassName: {win.ClassName}")
print(f"   ControlType: {win.ControlTypeName}")
print()

# 输出前 3 层子控件结构（聚焦输入框区域）
def dump_controls(control, depth=0, max_depth=4):
    if depth > max_depth:
        return
    indent = "  " * depth
    name = control.Name[:60] if control.Name else "(无名称)"
    print(f"{indent}├─ {control.ControlTypeName}: {name}")
    if depth < max_depth:
        for child in control.GetChildren():
            dump_controls(child, depth + 1, max_depth)

print("=== UI 结构（3层）===")
dump_controls(win, 0, 3)

# 特殊搜索：找 EditControl（输入框）
print("\n=== 搜索输入框（EditControl）===")
edits = win.GetChildren()
found_inputs = []
def find_edit(ctrl, depth=0):
    if depth > 5:
        return
    try:
        if ctrl.ControlTypeName == "EditControl":
            found_inputs.append({
                "name": ctrl.Name,
                "class": ctrl.ClassName,
                "automation_id": ctrl.AutomationId,
                "rect": str(ctrl.BoundingRectangle),
            })
    except:
        pass
    try:
        for child in ctrl.GetChildren():
            find_edit(child, depth + 1)
    except:
        pass

find_edit(win)
if found_inputs:
    for i, inp in enumerate(found_inputs):
        print(f"  输入框 #{i+1}: {inp}")
else:
    print("  (未找到 EditControl)")

# 找所有可编辑区域
print("\n=== 搜索 TextControl ===")
texts = []
def find_text(ctrl, depth=0):
    if depth > 5:
        return
    try:
        if ctrl.ControlTypeName == "TextControl" or ctrl.ControlTypeName == "DocumentControl":
            texts.append({
                "name": ctrl.Name[:40],
                "class": ctrl.ClassName,
                "automation_id": ctrl.AutomationId,
            })
    except:
        pass
    try:
        for child in ctrl.GetChildren():
            find_text(child, depth + 1)
    except:
        pass
find_text(win)
if texts:
    for t in texts:
        print(f"  {t}")
else:
    print("  (未找到)")
