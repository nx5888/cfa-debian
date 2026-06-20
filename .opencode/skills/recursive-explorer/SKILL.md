---
name: recursive-explorer
description: "递归探索模式 — 逐层穿透复杂代码库的工作范式。当需要审计跨3+3模块的Bug根因、理解多进程交互、或推理深层因果链时触发。核心循环: 读文件→理解→grep→读更多→串联证据→形成判断，每一步基于上一步的发现。"
metadata:
  builtin_skill_version: '1.0'
  cfa:
    emoji: 'R'
    requires:
      python: '>=3.10'
---

# 递归探索模式 — 递归探索器

## 适用场景

当以下任一条件满足时触发本技能：

- Bug 根因跨越 3+ 文件/模块
- 涉及多进程交互（如 gate_daemon/cfa_agent/GUI 三进程冲突）
- 需要逆向追踪因果链（现象→中间层→根因）
- 扁平式全量读入无法定位根因

## 核心工作循环

```
Read 文件A → 理解 → grep 搜索引用 → Read 更多文件 → 串联证据 → 形成判断
                              ↕
                   每一步基于上一步的发现
```

## 标准执行流程

### Step 1: 初始化探索链
```
deps_tools/python/python.exe .opencode/skills/recursive-explorer/_recursive_explorer.py init --task "任务描述" --start-file "首个文件的路径"
```

### Step 2: 读文件（理解当前层）
- 使用 Read 工具读取当前目标文件
- 识别：该文件的功能、关键函数、调用了哪些外部模块
- 记录发现到探索链
```
deps_tools/python/python.exe .opencode/skills/recursive-explorer/_recursive_explorer.py record --file "读的文件" --findings "关键发现" --next-target "下一个目标文件或搜索方向"
```

### Step 3: grep 搜索（跳转到相关模块）
- 基于上一步的发现，使用 grep 搜索相关符号/文件/模式
- grep 结果决定下一个 Read 目标

### Step 4: 迭代 Step 2-3，直到因果链闭合
- 因果链闭合的标志：找到了根因（不是中间现象）
- 每轮检查深度：gate_daemon 闪退的因果链穿过了 5 层，作为参考

### Step 5: 形成根因判断
```
deps_tools/python/python.exe .opencode/skills/recursive-explorer/_recursive_explorer.py conclude --root-cause "根因描述" --chain "文件A→文件B→文件C"
```

## 因果链深度参考

gate_daemon 闪退的真实因果链（5层）：

```
L1: start_gui.bat → _gui_server.py(startup_event)
L2:   → _start_gate_daemon()
L3:     → _kill_existing_gate_daemons()
L4:       → cfa_agent.py(run)    ← 跨文件跳跃
L5:         → p.kill()            ← 真正的根因
```

一般 Bug 根因在 3-5 层之间。如果在某一层发现不止一个下一步方向，选择最可能相关的那个继续，其他的暂存为分支。

## 与扁平模式的区别

| 维度 | 递归探索 | 扁平模式 |
|------|---------|---------|
| 读取策略 | 按需读取，只读当前需要的 | 全部塞入上下文 |
| 理解路径 | 由代码引用链自然引导 | 由输入顺序线性决定 |
| 穿透能力 | 可到第 5+ 层 | 通常停在第 1-2 层 |
| 上下文消耗 | 低，只保留当前路径 | 高，全部文件挤占 |
| 适合场景 | 跨模块因果链追查 | 单文件快速修改 |

## 停止条件（什么时候不用本技能）

- 根因已在第 3 层内确认 → 直接产出结论，不用继续深入
- 探索深度超过 7 层还没找到根因 → 可能方向错了，退回上一步重新 grep
- 修改单文件/改注释/简单任务 → 不需要本技能，用普通开发流程即可
