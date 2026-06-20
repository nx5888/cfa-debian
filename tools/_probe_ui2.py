"""探查 QwenPaw Console 内部结构"""
import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import uiautomation as auto

win = auto.WindowControl(searchDepth=1, Name="QwenPaw Desktop")
if not win.Exists(1):
    print("QwenPaw Desktop window not found")
    sys.exit(1)

# 找到 Console Pane
console_pane = win.PaneControl(Name="QwenPaw Console")
if not console_pane.Exists(1):
    print("QwenPaw Console pane not found")
    sys.exit(1)

print("=== QwenPaw Console 完整结构 ===")
def dump_all(ctrl, depth=0, max_depth=8):
    if depth > max_depth:
        return
    indent = "  " * depth
    try:
        name = ctrl.Name[:60] if ctrl.Name else "(无名称)"
        ctype = ctrl.ControlTypeName
        aid = ctrl.AutomationId or ""
        cls = ctrl.ClassName or ""
        print(f"{indent}{ctype}: \"{name}\" [id={aid}, class={cls}]")
    except:
        print(f"{indent}(error reading control)")
    try:
        children = ctrl.GetChildren()
        for child in children:
            dump_all(child, depth + 1, max_depth)
    except:
        pass

dump_all(console_pane, 0, 8)
