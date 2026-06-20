"""方案对比：唤醒 QwenPaw Agent 的最佳路径"""

方案A = """
SendKeys 暴力注入（推荐）

流程：
  1. win32gui.FindWindow(None, "QwenPaw Desktop") → hwnd
  2. win32gui.SetForegroundWindow(hwnd)
  3. shell.SendKeys("任务消息{ENTER}")

优点：
  - 零依赖（win32gui 自带）
  - 最暴力，没有任何中间层
  - 用户实时可见输入过程
  - 回车后 Agent 在原有会话中收到消息
  
缺点：
  - 窗口必须存在且可激活
  - 用户正在输入时可能抢焦点
  - SendKeys 对中文支持有限（需改用 SendInput/InsertText）

可行性：
  - comtypes 已安装，可用 ctypes 调 user32
  - 或直接用 powershell: $wshell.SendKeys()
"""

方案B = """
UIA + Edge WebView 注入

流程：
  1. 通过 UIA 找到 HubWebView (DocumentControl)
  2. 调用 pattern 注入文本
  3. 找到发送按钮并 Invoke

优点：
  - 不抢焦点（后台操作）
  - 精确控制目标

缺点：
  - Edge WebView 内部 HTML 的 UIA 支持不稳定
  - 不同版本 Edge 结构可能变化
  - 实现复杂度高
"""

方案C = """
clipboard + Ctrl+V + Enter

流程：
  1. 消息写入剪贴板
  2. 激活窗口
  3. Ctrl+V → Enter

优点：
  - 中文完美支持（clipboard 有 UTF-8）
  - 比 SendKeys 更可靠

缺点：
  - 会污染剪贴板
  - 一样要抢焦点
"""

# 用户倾向：方案A 最暴力直接
