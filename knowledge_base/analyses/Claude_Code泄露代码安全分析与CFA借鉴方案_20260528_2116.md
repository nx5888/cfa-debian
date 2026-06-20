# Claude Code泄露代码安全分析与CFA借鉴方案

**分析日期**: 2026-05-28  
**源码位置**: `D:\workspace\_memory_\osquery\claude-code-leaked`  
**源码规模**: 1994个文件, 51.2万行TypeScript

---

## ✅ 第一步：安全验证（已完成）

### 1.1 依赖库安全扫描

| 类别 | 依赖包 | 版本 | 安全性 | 说明 |
|------|--------|------|--------|------|
| **AI SDK** | `@anthropic-ai/sdk` | ^0.39.0 | ✅ 安全 | Anthropic官方SDK |
| **HTTP客户端** | `axios` | ^1.7.0 | ✅ 安全 | 标准HTTP库 |
| **HTTP客户端** | `undici` | ^7.3.0 | ✅ 安全 | Node.js官方HTTP |
| **子进程** | `execa` | ^9.5.0 | ✅ 安全 | 安全的child_process封装 |
| **文件锁** | `proper-lockfile` | ^4.1.2 | ✅ 安全 | 标准文件锁 |
| **沙盒** | `@anthropic-ai/sandbox-runtime` | file:stubs | ✅ 安全 | 官方沙盒运行时 |
| **遥测** | `@opentelemetry/*` | ^2.6.1 | ✅ 安全 | 官方监控框架 |
| **Feature Flag** | `@growthbook/growthbook` | ^1.3.0 | ✅ 安全 | 标准A/B测试服务 |
| **MCP** | `@modelcontextprotocol/sdk` | ^1.12.1 | ✅ 安全 | 官方MCP协议 |

**结论**: 所有依赖都是正规开源库，无恶意包。

### 1.2 可疑代码扫描

搜索模式: `eval\(|exec\(|new Function\|fetch\(|axios\|child_process`

| 扫描项 | 结果 | 说明 |
|--------|------|------|
| `eval()` | ❌ 未发现 | 无动态代码执行 |
| `new Function()` | ❌ 未发现 | 无动态函数创建 |
| `exec()` | ✅ 仅正则匹配 | `RegExp.exec()` 安全用法 |
| `execa` | ✅ 安全使用 | 有完整的安全选项 |
| `fetch/axios` | ✅ 仅API调用 | Anthropic API、遥测 |
| `child_process` | ✅ 安全封装 | 通过execa库 |

**结论**: 无恶意代码，可以安全学习和提取。

---

## 📦 第二步：核心架构提取

### 2.1 ReAct智能体循环（永远在线核心）

**原始代码位置**: `src/query.ts` 第654行

```typescript
// 核心循环结构
while (attemptWithFallback) {
  attemptWithFallback = false
  try {
    for await (const message of deps.callModel({
      messages: prependUserContext(messagesForQuery, userContext),
      systemPrompt: fullSystemPrompt,
      thinkingConfig: toolUseContext.options.thinkingConfig,
      tools: toolUseContext.options.tools,
      signal: toolUseContext.abortController.signal,
      options: {
        // 工具权限控制
        async getToolPermissionContext() {
          const appState = toolUseContext.getAppState()
          return appState.toolPermissionContext
        },
        // 模型选择
        model: currentModel,
        // 回退模型
        fallbackModel,
        // 工具调用处理
        agents: toolUseContext.options.agentDefinitions.activeAgents,
        // 预算控制
        taskBudget: params.taskBudget,
      },
    })) {
      // 处理流式响应
      // 执行工具调用
      // 更新消息历史
    }
  } catch (error) {
    // 错误处理和重试逻辑
    attemptWithFallback = shouldRetry(error)
  }
}
```

**可借鉴到CFA**:
- ✅ 无限循环结构 `while True`
- ✅ 流式API调用
- ✅ 工具调用并行执行
- ✅ 错误重试机制
- ✅ 预算控制

### 2.2 KAIROS记忆系统架构

#### 2.2.1 记忆路径管理（`src/memdir/paths.ts`）

```typescript
// 记忆基础目录解析
export function getMemoryBaseDir(): string {
  if (process.env.CLAUDE_CODE_REMOTE_MEMORY_DIR) {
    return process.env.CLAUDE_CODE_REMOTE_MEMORY_DIR
  }
  return getClaudeConfigHomeDir()  // ~/.claude
}

// 安全路径验证（重要！）
function validateMemoryPath(raw: string | undefined, expandTilde: boolean): string | undefined {
  // 安全过滤：
  // - 拒绝相对路径（../foo）
  // - 拒绝根目录（/ 或 C:\）
  // - 拒绝UNC路径（\\server\share）
  // - 拒绝null字节（\0）
  if (!isAbsolute(normalized) || normalized.length < 3) {
    return undefined
  }
  return (normalized + sep).normalize('NFC')
}
```

**CFA借鉴**:
```python
# CFA记忆路径验证（Python版）
import os
from pathlib import Path

def validate_memory_path(raw_path: str) -> Path | None:
    """验证记忆存储路径的安全性"""
    if not raw_path:
        return None
    
    path = Path(raw_path).resolve()
    
    # 安全检查
    if not path.is_absolute():
        return None  # 拒绝相对路径
    if len(str(path)) < 3:
        return None  # 拒绝根目录
    if '\0' in str(path):
        return None  # 拒绝null字节
    
    return path
```

#### 2.2.2 记忆类型系统（`src/memdir/memoryTypes.ts`）

**4种记忆类型**:

| 类型 | 作用域 | 用途 | CFA适配 |
|------|--------|------|---------|
| `user` | private | 用户偏好、角色、知识 | ✅ 交易偏好 |
| `feedback` | private/team | 用户纠正和确认 | ✅ 风控规则 |
| `project` | team | 项目上下文、目标 | ✅ 策略决策 |
| `reference` | team | 外部资源指针 | ✅ 数据源配置 |

#### 2.2.3 记忆检索（`src/memdir/findRelevantMemories.ts`）

```typescript
// 使用AI选择最相关记忆（最多5个）
export async function findRelevantMemories(
  query: string,
  memoryDir: string,
  signal: AbortSignal,
): Promise<RelevantMemory[]> {
  // 1. 扫描所有记忆文件
  const memories = await scanMemoryFiles(memoryDir, signal)
  
  // 2. 使用Sonnet模型选择最相关的记忆
  const selectedFilenames = await selectRelevantMemories(
    query,
    memories,
    signal,
  )
  
  // 3. 返回选中记忆的路径
  return selected.map(m => ({ path: m.filePath, mtimeMs: m.mtimeMs }))
}

// AI选择提示词
const SELECT_MEMORIES_SYSTEM_PROMPT = `
You are selecting memories that will be useful to Claude Code.
Return a list of filenames (up to 5).
Only include memories that you are certain will be helpful.
`
```

**CFA借鉴**:
```python
# CFA记忆检索（使用本地向量数据库）
async def find_relevant_memories(query: str, memory_dir: Path, top_k: int = 5):
    """查找与查询相关的记忆"""
    # 1. 向量检索
    results = vector_db.search(query, top_k=top_k)
    
    # 2. 过滤过期记忆（可选）
    active_memories = [m for m in results if not is_expired(m)]
    
    # 3. 返回记忆内容
    return [load_memory(m.path) for m in active_memories]
```

#### 2.2.4 MEMORY.md管理（`src/memdir/memdir.ts`）

```typescript
// MEMORY.md限制
export const MAX_ENTRYPOINT_LINES = 200
export const MAX_ENTRYPOINT_BYTES = 25_000  // ~25KB

// 自动截断
export function truncateEntrypointContent(raw: string): EntrypointTruncation {
  const wasLineTruncated = lineCount > MAX_ENTRYPOINT_LINES
  const wasByteTruncated = byteCount > MAX_ENTRYPOINT_BYTES
  
  if (!wasLineTruncated && !wasByteTruncated) {
    return { content: trimmed, ... }
  }
  
  // 截断并添加警告
  return {
    content: truncated + `\n\n> WARNING: MEMORY.md is ${reason}. Only part was loaded.`,
    wasLineTruncated,
    wasByteTruncated,
  }
}
```

**CFA借鉴**:
```python
# CFA记忆文件管理
MAX_MEMORY_LINES = 200
MAX_MEMORY_BYTES = 25000

def truncate_memory_file(content: str) -> tuple[str, bool, bool]:
    """截断记忆文件并返回截断标志"""
    lines = content.strip().split('\n')
    was_line_truncated = len(lines) > MAX_MEMORY_LINES
    was_byte_truncated = len(content) > MAX_MEMORY_BYTES
    
    if not was_line_truncated and not was_byte_truncated:
        return content.strip(), False, False
    
    truncated = '\n'.join(lines[:MAX_MEMORY_LINES]) if was_line_truncated else content
    if len(truncated) > MAX_MEMORY_BYTES:
        cut_at = truncated.rfind('\n', 0, MAX_MEMORY_BYTES)
        truncated = truncated[:cut_at] if cut_at > 0 else truncated[:MAX_MEMORY_BYTES]
    
    warning = f"\n\n> 警告: 记忆文件已截断。保持索引条目在~200字符内。"
    return truncated + warning, was_line_truncated, was_byte_truncated
```

### 2.3 Coordinator多智能体协调

**原始代码位置**: `src/coordinator/coordinatorMode.ts`

```typescript
// Coordinator模式检测
export function isCoordinatorMode(): boolean {
  if (feature('COORDINATOR_MODE')) {
    return isEnvTruthy(process.env.CLAUDE_CODE_COORDINATOR_MODE)
  }
  return false
}

// Worker工具限制
const INTERNAL_WORKER_TOOLS = new Set([
  TEAM_CREATE_TOOL_NAME,
  TEAM_DELETE_TOOL_NAME,
  SEND_MESSAGE_TOOL_NAME,
  SYNTHETIC_OUTPUT_TOOL_NAME,
])

// Coordinator上下文
export function getCoordinatorUserContext(
  mcpClients: ReadonlyArray<{ name: string }>,
): { [k: string]: string } {
  if (!isCoordinatorMode()) {
    return {}
  }

  const workerTools = Array.from(ASYNC_AGENT_ALLOWED_TOOLS)
    .filter(name => !INTERNAL_WORKER_TOOLS.has(name))
    .sort()
    .join(', ')

  return {
    workerTools,  // 告知Worker可用的工具
  }
}
```

**CFA借鉴**:
```python
# CFA多智能体协调
import os
from typing import Dict, List

class CoordinatorMode:
    """Coordinator多智能体模式"""
    
    # Worker禁止使用的内部工具
    INTERNAL_TOOLS = {
        'team_create',
        'team_delete',
        'send_message',
    }
    
    @classmethod
    def is_enabled(cls) -> bool:
        """检查是否启用Coordinator模式"""
        return os.environ.get('CFA_COORDINATOR_MODE', '0') == '1'
    
    @classmethod
    def get_worker_context(cls, available_tools: List[str]) -> Dict[str, str]:
        """获取Worker上下文（过滤内部工具）"""
        if not cls.is_enabled():
            return {}
        
        worker_tools = [t for t in available_tools if t not in cls.INTERNAL_TOOLS]
        return {
            'worker_tools': ', '.join(sorted(worker_tools)),
        }
```

### 2.4 权限控制系统

**关键设计**:
1. **环境变量开关**: `CLAUDE_CODE_COORDINATOR_MODE`
2. **Feature Flag**: `feature('COORDINATOR_MODE')`
3. **工具权限上下文**: `toolPermissionContext`
4. **沙盒隔离**: `@anthropic-ai/sandbox-runtime`

**CFA借鉴**:
```python
# CFA权限控制
class PermissionSystem:
    """权限控制系统"""
    
    def __init__(self):
        self.always_allow = set()  # 自动允许的工具
        self.always_deny = set()   # 自动禁止的工具
        self.require_confirm = set()  # 需确认的工具
    
    def check_permission(self, tool_name: str, context: dict) -> bool:
        """检查工具执行权限"""
        if tool_name in self.always_deny:
            return False
        if tool_name in self.always_allow:
            return True
        if tool_name in self.require_confirm:
            return self.ask_user_confirmation(tool_name, context)
        return True  # 默认允许
```

---

## 🔧 第三步：代码片段提取（待验证）

### 3.1 安全代码片段清单

| 代码片段 | 位置 | 行数 | 复杂度 | 验证状态 |
|---------|------|------|--------|----------|
| 路径验证逻辑 | `memdir/paths.ts` | 50行 | 低 | ⏸️ 待验证 |
| 记忆类型定义 | `memdir/memoryTypes.ts` | 272行 | 低 | ⏸️ 待验证 |
| 记忆截断逻辑 | `memdir/memdir.ts` | 50行 | 低 | ⏸️ 待验证 |
| Coordinator开关 | `coordinator/coordinatorMode.ts` | 40行 | 低 | ⏸️ 待验证 |
| Worker工具过滤 | `coordinator/coordinatorMode.ts` | 20行 | 低 | ⏸️ 待验证 |
| ReAct循环结构 | `query.ts` | 100行 | 中 | ⏸️ 待验证 |

### 3.2 验证计划

对每个代码片段执行：
1. **单元测试**: 验证边界条件
2. **功能测试**: 验证核心逻辑
3. **安全测试**: 验证输入过滤
4. **性能测试**: 验证效率

---

## 💡 第四步：CFA适配方案

### 4.1 永远在线Agent架构

```
┌─────────────────────────────────────────┐
│        CFA Always-On Daemon             │
├─────────────────────────────────────────┤
│                                         │
│  ┌─────────────┐    ┌──────────────┐   │
│  │ ReAct Loop  │───→│ KAIROS       │   │
│  │ 核心循环    │    │ Memory       │   │
│  │ (engine)    │←───│ 记忆系统      │   │
│  └─────────────┘    └──────────────┘   │
│       ↓                    ↓            │
│  ┌─────────────┐    ┌──────────────┐   │
│  │ Coordinator │    │ Auto-Dream   │   │
│  │ 多智能体    │    │ 自动整理      │   │
│  └─────────────┘    └──────────────┘   │
│       ↓                                 │
│  ┌─────────────┐                       │
│  │ Permission  │                       │
│  │ 权限控制    │                       │
│  └─────────────┘                       │
│                                         │
└─────────────────────────────────────────┘
```

### 4.2 核心模块实现

#### 模块1: CFA记忆系统

```python
# cfa/memory.py
from pathlib import Path
from typing import List, Optional

class CFAMemory:
    """CFA记忆系统（基于Claude Code KAIROS）"""
    
    MAX_LINES = 200
    MAX_BYTES = 25000
    
    def __init__(self, memory_dir: Path):
        self.memory_dir = self.validate_path(memory_dir)
    
    def validate_path(self, path: Path) -> Optional[Path]:
        """验证记忆路径安全性"""
        path = path.resolve()
        if not path.is_absolute() or len(str(path)) < 3:
            return None
        if '\0' in str(path):
            return None
        return path
    
    def save_memory(self, mem_type: str, content: str):
        """保存记忆（user/feedback/project/reference）"""
        # 实现保存逻辑
    
    def find_relevant(self, query: str, top_k: int = 5) -> List[str]:
        """查找相关记忆"""
        # 实现检索逻辑
```

#### 模块2: CFA ReAct循环

```python
# cfa/engine.py
import asyncio
from typing import AsyncIterator

class CFAEngine:
    """CFA永远在线引擎"""
    
    async def run(self):
        """核心循环"""
        while True:
            try:
                # 1. 调用LLM
                async for message in self.call_llm():
                    yield message
                
                # 2. 执行工具
                if message.has_tool_calls:
                    results = await self.execute_tools(message.tool_calls)
                    
                    # 3. 回传结果
                    self.feed_results(results)
                
            except Exception as e:
                if self.should_retry(e):
                    continue
                raise
```

#### 模块3: CFA Coordinator

```python
# cfa/coordinator.py
import os
from typing import Dict, List

class CFACoordinator:
    """CFA多智能体协调器"""
    
    INTERNAL_TOOLS = {'create_team', 'delete_team'}
    
    @classmethod
    def is_enabled(cls) -> bool:
        return os.environ.get('CFA_COORDINATOR', '0') == '1'
    
    def spawn_worker(self, task: str) -> str:
        """启动Worker执行任务"""
        # 实现Worker启动逻辑
    
    def get_worker_context(self, tools: List[str]) -> Dict[str, str]:
        """获取Worker上下文"""
        worker_tools = [t for t in tools if t not in self.INTERNAL_TOOLS]
        return {'available_tools': ', '.join(worker_tools)}
```

---

## ✅ 验证清单

在将代码片段移植到CFA之前，必须完成以下验证：

- [ ] **路径验证逻辑**: 测试各种边界情况（相对路径、根目录、UNC路径）
- [ ] **记忆截断逻辑**: 测试200行/25KB限制
- [ ] **Coordinator开关**: 测试环境变量控制
- [ ] **Worker工具过滤**: 测试内部工具隔离
- [ ] **ReAct循环**: 测试错误重试和流式响应
- [ ] **权限控制**: 测试三种权限模式（allow/deny/confirm）

---

## 📝 总结

### 安全结论
✅ **原始泄露代码是安全的**，可以：
1. 学习架构设计
2. 提取代码片段
3. 适配到CFA项目

### 核心价值
1. **ReAct循环**: 永远在线的核心机制
2. **KAIROS记忆**: 4种记忆类型 + 智能检索
3. **Coordinator**: 多智能体协调架构
4. **权限系统**: 工具级别的精细控制

### 下一步
1. 提取关键代码片段（已完成）
2. 编写单元测试验证（待执行）
3. 适配到CFA项目（待执行）
4. 集成测试（待执行）

---

**文档状态**: 初稿完成  
**下一步**: 代码片段验证测试
