# osquery Table Plugin 开发技术指南

> Phase 1 核心技术卡点突破
> 
> 研究时间：2026-05-28
> 源码版本：osquery 5.23.0 (master)

---

## 一、Table Plugin 最小可运行示例

### 1.1 完整开发流程（5步）

```
步骤1: 定义 .table Schema
    ↓
步骤2: 实现 Generator 函数 (C++)
    ↓
步骤3: 注册表插件 (REGISTER_EXTERNAL)
    ↓
步骤4: 编译为 Extension (共享库/独立进程)
    ↓
步骤5: 加载到 osqueryd 并测试
```

### 1.2 示例：CFA知识库状态表

#### **步骤1：定义 knowledge_state.table**

```table
// specs/cfa/knowledge_state.table
table_name("knowledge_state")
description("CFA knowledge base state and FCG integrity")
schema([
    Column("file_path", TEXT, "Knowledge file path", index=True, optimized=True),
    Column("file_hash", TEXT, "SHA256 content hash"),
    Column("last_modified", BIGINT, "Last modification time (epoch)"),
    Column("fcg_score", DOUBLE, "FCG cognitive pollution score (0-1)"),
    Column("integrity", TEXT, "CLEAN/SUSPECT/CONTAMINATED"),
    Column("vector_count", INTEGER, "ChromaDB vector entries"),
])
attributes(cacheable=True, event_based=True)
implementation("knowledge_state@genKnowledgeState")
```

**关键字段说明**：
- `file_hash` - 内容哈希（避免时间戳误差，按Qwen建议）
- `cacheable=True` - 允许缓存查询结果
- `event_based=True` - 支持事件驱动（文件变更时触发）

#### **步骤2：实现 Generator 函数 (C++)**

```cpp
// osquery/tables/cfa/knowledge_state.cpp
#include <osquery/core/tables.h>
#include <osquery/filesystem/filesystem.h>
#include <osquery/logger/logger.h>
#include <osquery/sql/dynamic_table_row.h>
#include <osquery/hashing/hashing.h>

namespace osquery {
namespace tables {

// 前向声明
QueryData genKnowledgeStateImpl(QueryContext& context, Logger& logger);

/**
 * @brief Generator 函数 - 核心实现
 * 
 * @param context 查询上下文（包含WHERE约束、缓存等）
 * @return QueryData 结果集（行列表）
 */
QueryData genKnowledgeState(QueryContext& context) {
  if (hasNamespaceConstraint(context)) {
    return generateInNamespace(context, "knowledge_state", genKnowledgeStateImpl);
  } else {
    GLOGLogger logger;
    return genKnowledgeStateImpl(context, logger);
  }
}

QueryData genKnowledgeStateImpl(QueryContext& context, Logger& logger) {
  QueryData results;
  
  // 1. 获取查询约束（可选优化）
  auto paths = context.constraints["file_path"].getAll(EQUALS);
  
  // 2. 扫描知识库目录
  fs::path kb_dir = "/path/to/_memory/knowledge_base";
  
  if (!fs::exists(kb_dir) || !fs::is_directory(kb_dir)) {
    LOG(WARNING) << "Knowledge base directory not found: " << kb_dir;
    return results;
  }
  
  // 3. 遍历每个知识文件
  for (const auto& entry : fs::directory_iterator(kb_dir)) {
    if (!fs::is_regular_file(entry.path())) {
      continue;
    }
    
    // 4. 如果指定了path约束，跳过不匹配的
    if (!paths.empty() && paths.find(entry.path().string()) == paths.end()) {
      continue;
    }
    
    // 5. 构建结果行
    Row r;
    r["file_path"] = entry.path().string();
    
    // 6. 计算文件哈希（Qwen建议的防误差机制）
    auto hashes = hashMultiFromFile(
        HASH_TYPE_SHA256, 
        entry.path().string()
    );
    r["file_hash"] = hashes.sha256;
    
    // 7. 获取修改时间
    r["last_modified"] = std::to_string(
        fs::last_write_time(entry).time_since_epoch().count()
    );
    
    // 8. 调用FCG检测（假设已有C++接口）
    double fcg_score = calculate_fcg_score(entry.path());
    r["fcg_score"] = std::to_string(fcg_score);
    
    // 9. 分类完整性
    if (fcg_score < 0.3) {
      r["integrity"] = "CLEAN";
    } else if (fcg_score < 0.7) {
      r["integrity"] = "SUSPECT";
    } else {
      r["integrity"] = "CONTAMINATED";
    }
    
    // 10. 统计向量数（调用ChromaDB API）
    r["vector_count"] = std::to_string(
        count_vectors_in_chromadb(entry.path().string())
    );
    
    results.push_back(r);
  }
  
  return results;
}

} // namespace tables
} // namespace osquery
```

#### **步骤3：注册表插件**

```cpp
// 在文件末尾添加
REGISTER_EXTERNAL(
    tables::genKnowledgeState,  // Generator函数
    "table",                     // 注册表类型
    "knowledge_state"            // 表名
);
```

#### **步骤4：编译配置**

**方案A：编译为独立Extension进程（推荐）**

```cmake
# CMakeLists.txt (简化版)
add_executable(cfa_extension
  osquery/tables/cfa/knowledge_state.cpp
  osquery/tables/cfa/trading_signals.cpp
)

target_link_libraries(cfa_extension
  osquery_sdk
  boost_filesystem
  boost_system
)

# 安装到Extension目录
install(TARGETS cfa_extension
  DESTINATION bin/osquery/extensions
)
```

**编译命令（Windows MSVC）**：
```powershell
# 1. 配置CMake
cmake -B build -G "Visual Studio 17 2022" -A x64

# 2. 编译
cmake --build build --config Release --target cfa_extension

# 3. 输出
# build/bin/Release/cfa_extension.exe
```

**方案B：编译为共享库（Module）**

```cmake
add_library(cfa_module SHARED
  osquery/tables/cfa/knowledge_state.cpp
)

# 导出模块初始化函数
target_compile_definitions(cfa_module PRIVATE
  EXPORT_FUNCTION=__declspec(dllexport)
)
```

#### **步骤5：加载与测试**

**启动osqueryd并加载Extension**：
```bash
# 方法1：命令行参数
osqueryd --extension=/path/to/cfa_extension.exe

# 方法2：配置文件 (osquery.conf)
{
  "extensions": {
    "autoload": "/path/to/cfa_extension.exe"
  }
}

# 方法3：手动注册（运行时）
osqueryi
> .extensions
> /path/to/cfa_extension.exe
```

**测试SQL查询**：
```sql
-- 查询所有知识库状态
SELECT * FROM knowledge_state;

-- 查询特定文件
SELECT * FROM knowledge_state 
WHERE file_path = '/path/to/_memory/knowledge_base/test.md';

-- 查询污染文件
SELECT file_path, fcg_score, integrity 
FROM knowledge_state 
WHERE integrity = 'CONTAMINATED';

-- 关联进程监控
SELECT k.file_path, p.name, p.pid
FROM knowledge_state k
CROSS JOIN processes p
WHERE k.integrity = 'SUSPECT';
```

---

## 二、Generator 函数与外部进程通信

### 2.1 通信架构设计

```
┌─────────────────────┐         ┌──────────────────────┐
│   osqueryd (C++)    │         │  CFA Agent (Python)  │
│                     │         │                      │
│  genKnowledgeState()│◄───────►|  FCG Engine          │
│  (Generator)        │ Socket  |  ChromaDB API        │
│                     │         |  Knowledge Manager   │
└─────────────────────┘         └──────────────────────┘
         │                                │
    [SQLite查询]                    [业务逻辑处理]
```

### 2.2 Unix Domain Socket / Named Pipe 方案

#### **Python侧：CFA服务进程**

```python
# cfa_extension_server.py
import socket
import json
import os
import hashlib
from pathlib import Path

class CFAExtensionServer:
    def __init__(self, socket_path="/tmp/cfa_extension.sock"):
        self.socket_path = socket_path
        self.kb_dir = Path("/path/to/_memory/knowledge_base")
        
        # Windows使用Named Pipe
        if os.name == 'nt':
            self.socket_path = r"\\.\pipe\cfa_extension"
    
    def start(self):
        """启动IPC服务"""
        if os.path.exists(self.socket_path):
            os.unlink(self.socket_path)
        
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(self.socket_path)
        server.listen(5)
        
        print(f"CFA Extension Server listening on {self.socket_path}")
        
        while True:
            conn, _ = server.accept()
            self.handle_request(conn)
    
    def handle_request(self, conn):
        """处理单个请求"""
        try:
            # 接收JSON请求
            data = conn.recv(4096).decode('utf-8')
            request = json.loads(data)
            
            action = request.get("action")
            
            if action == "query_knowledge_state":
                result = self.query_knowledge_state(request)
            elif action == "calculate_fcg":
                result = self.calculate_fcg(request)
            else:
                result = {"error": "Unknown action"}
            
            # 返回JSON结果
            conn.send(json.dumps(result).encode('utf-8'))
        
        finally:
            conn.close()
    
    def query_knowledge_state(self, request):
        """查询知识库状态"""
        results = []
        
        for file_path in self.kb_dir.glob("*.md"):
            # 计算文件哈希
            file_hash = self.calculate_file_hash(file_path)
            
            # 获取修改时间
            mtime = int(file_path.stat().st_mtime)
            
            # 调用FCG检测
            fcg_score = self.calculate_fcg_score(file_path)
            
            # 统计向量数
            vector_count = self.count_vectors(file_path.stem)
            
            results.append({
                "file_path": str(file_path),
                "file_hash": file_hash,
                "last_modified": mtime,
                "fcg_score": fcg_score,
                "integrity": self.classify_integrity(fcg_score),
                "vector_count": vector_count
            })
        
        return {"status": "success", "data": results}
    
    def calculate_file_hash(self, file_path):
        """计算SHA256哈希"""
        sha256 = hashlib.sha256()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()
    
    def calculate_fcg_score(self, file_path):
        """调用FCG引擎计算污染分数"""
        # 这里调用现有的 _fcg_engine.py
        # 简化示例：返回随机分数
        import random
        return random.uniform(0, 1)
    
    def classify_integrity(self, fcg_score):
        """分类完整性"""
        if fcg_score < 0.3:
            return "CLEAN"
        elif fcg_score < 0.7:
            return "SUSPECT"
        else:
            return "CONTAMINATED"
    
    def count_vectors(self, collection_name):
        """查询ChromaDB向量数"""
        # 调用 cnx_chroma.py
        # 简化示例：返回固定值
        return 42

if __name__ == "__main__":
    server = CFAExtensionServer()
    server.start()
```

#### **C++侧：Generator函数通过Socket调用Python**

```cpp
// osquery/tables/cfa/knowledge_state_ipc.cpp
#include <osquery/core/tables.h>
#include <osquery/logger/logger.h>
#include <osquery/sql/dynamic_table_row.h>

#ifdef WIN32
#include <windows.h>
#else
#include <sys/socket.h>
#include <sys/un.h>
#endif

#include <string>
#include <json/json.h> // 需要nlohmann/json或jsoncpp

namespace osquery {
namespace tables {

/**
 * @brief 通过IPC调用CFA Extension Server
 */
std::string call_cfa_extension(const std::string& action, 
                                const Json::Value& params) {
#ifdef WIN32
  // Windows Named Pipe
  HANDLE pipe = CreateFile(
      L"\\\\.\\pipe\\cfa_extension",
      GENERIC_READ | GENERIC_WRITE,
      0,
      NULL,
      OPEN_EXISTING,
      0,
      NULL
  );
  
  if (pipe == INVALID_HANDLE_VALUE) {
    LOG(ERROR) << "Failed to connect to CFA Extension Server";
    return "";
  }
  
  // 构造JSON请求
  Json::Value request;
  request["action"] = action;
  request["params"] = params;
  
  Json::FastWriter writer;
  std::string request_str = writer.write(request);
  
  // 发送请求
  DWORD bytes_written;
  WriteFile(pipe, request_str.c_str(), request_str.length(), &bytes_written, NULL);
  
  // 接收响应
  char buffer[4096];
  DWORD bytes_read;
  ReadFile(pipe, buffer, sizeof(buffer), &bytes_read, NULL);
  buffer[bytes_read] = '\0';
  
  CloseHandle(pipe);
  
  return std::string(buffer);
  
#else
  // Unix Domain Socket (Linux/macOS)
  int sock = socket(AF_UNIX, SOCK_STREAM, 0);
  struct sockaddr_un addr;
  memset(&addr, 0, sizeof(addr));
  addr.sun_family = AF_UNIX;
  strncpy(addr.sun_path, "/tmp/cfa_extension.sock", sizeof(addr.sun_path) - 1);
  
  connect(sock, (struct sockaddr*)&addr, sizeof(addr));
  
  // 发送/接收逻辑同上
  // ...
  
  close(sock);
  return response;
#endif
}

QueryData genKnowledgeStateImpl(QueryContext& context, Logger& logger) {
  QueryData results;
  
  // 1. 调用Python Extension Server
  Json::Value params;
  std::string response = call_cfa_extension("query_knowledge_state", params);
  
  if (response.empty()) {
    LOG(ERROR) << "No response from CFA Extension Server";
    return results;
  }
  
  // 2. 解析JSON响应
  Json::Value root;
  Json::Reader reader;
  if (!reader.parse(response, root)) {
    LOG(ERROR) << "Failed to parse JSON response";
    return results;
  }
  
  // 3. 构建结果集
  for (const auto& item : root["data"]) {
    Row r;
    r["file_path"] = item["file_path"].asString();
    r["file_hash"] = item["file_hash"].asString();
    r["last_modified"] = item["last_modified"].asString();
    r["fcg_score"] = item["fcg_score"].asString();
    r["integrity"] = item["integrity"].asString();
    r["vector_count"] = item["vector_count"].asString();
    
    results.push_back(r);
  }
  
  return results;
}

} // namespace tables
} // namespace osquery
```

### 2.3 性能优化建议

| 优化策略 | 实现方式 | 预期效果 |
|---------|---------|---------|
| **结果缓存** | 利用osquery内置cache机制 | 减少IPC调用70% |
| **异步预加载** | 后台线程定期查询Python服务 | 查询延迟<10ms |
| **增量更新** | 对比file_hash判断是否重新计算 | 避免重复FCG检测 |
| **连接池** | 复用Socket连接 | 减少握手开销 |

---

## 三、跨平台编译注意事项

### 3.1 三大平台对比

| 平台 | 编译器 | 构建系统 | 特殊处理 |
|------|--------|---------|---------|
| **Windows** | MSVC 2022 | CMake + Visual Studio | Named Pipe, 路径分隔符 |
| **Linux** | GCC 9+ | CMake + Make/Ninja | Unix Socket, file permissions |
| **macOS** | Clang 12+ | CMake + Xcode | Unix Socket, sandbox限制 |

### 3.2 Windows MSVC 特殊处理

#### **1. 路径处理**
```cpp
#include <osquery/utils/info/platform_type.h>

std::string normalize_path(const std::string& path) {
  if (isPlatform(PlatformType::TYPE_WINDOWS)) {
    // Windows: 反斜杠转义
    std::string normalized = path;
    std::replace(normalized.begin(), normalized.end(), '/', '\\');
    return normalized;
  }
  return path;
}
```

#### **2. Named Pipe vs Unix Socket**
```cpp
#ifdef WIN32
  // Windows Named Pipe
  HANDLE pipe = CreateFile(
      L"\\\\.\\pipe\\cfa_extension",
      GENERIC_READ | GENERIC_WRITE,
      0, NULL, OPEN_EXISTING, 0, NULL
  );
#else
  // Unix Domain Socket
  int sock = socket(AF_UNIX, SOCK_STREAM, 0);
  struct sockaddr_un addr;
  addr.sun_family = AF_UNIX;
  strncpy(addr.sun_path, "/tmp/cfa_extension.sock", sizeof(addr.sun_path) - 1);
#endif
```

#### **3. 文件权限**
```cpp
#ifdef WIN32
  // Windows: 使用 _access()
  if (_access(path.c_str(), 0) != 0) {
    LOG(ERROR) << "File not accessible: " << path;
    return results;
  }
#else
  // POSIX: 使用 access()
  if (access(path.c_str(), R_OK) != 0) {
    LOG(ERROR) << "File not readable: " << path;
    return results;
  }
#endif
```

### 3.3 CMake跨平台配置

```cmake
cmake_minimum_required(VERSION 3.15)
project(cfa_extension)

# 通用配置
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# 平台特定配置
if(WIN32)
  # Windows MSVC
  add_definitions(-DWIN32 -D_CRT_SECURE_NO_WARNINGS)
  set(PLATFORM_LIBS ws2_32 advapi32)
  
  # Named Pipe不需要额外链接
  
elseif(APPLE)
  # macOS Clang
  set(PLATFORM_LIBS)
  set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -mmacosx-version-min=10.15")
  
elseif(UNIX)
  # Linux GCC
  set(PLATFORM_LIBS pthread)
endif()

# 编译Extension
add_executable(cfa_extension
  src/knowledge_state.cpp
  src/trading_signals.cpp
  src/ipc_client.cpp
)

target_link_libraries(cfa_extension
  ${OSQUERY_SDK_LIBRARIES}
  ${PLATFORM_LIBS}
)

# 安装
install(TARGETS cfa_extension
  RUNTIME DESTINATION bin  # Windows
  LIBRARY DESTINATION lib  # Linux/macOS
)
```

### 3.4 编译脚本（PowerShell）

```powershell
# build_cfa_extension.ps1
param(
    [string]$BuildType = "Release",
    [string]$Generator = "Visual Studio 17 2022"
)

$ErrorActionPreference = "Stop"

# 1. 配置CMake
Write-Host "Configuring CMake..." -ForegroundColor Cyan
cmake -B build `
      -G $Generator `
      -A x64 `
      -DCMAKE_BUILD_TYPE=$BuildType `
      -DOSQUERY_SDK_PATH="D:\workspace\_memory_\osquery\osquery-master"

# 2. 编译
Write-Host "Building..." -ForegroundColor Cyan
cmake --build build --config $BuildType --target cfa_extension

# 3. 输出
$exe_path = "build\bin\$BuildType\cfa_extension.exe"
if (Test-Path $exe_path) {
    Write-Host "✓ Build successful: $exe_path" -ForegroundColor Green
} else {
    Write-Host "✗ Build failed" -ForegroundColor Red
    exit 1
}
```

---

## 四、Phase 1 实施检查清单

### 4.1 开发环境准备

- [ ] 安装Visual Studio 2022（含C++桌面开发）
- [ ] 安装CMake 3.15+
- [ ] 编译osquery SDK（或使用预编译库）
- [ ] 配置Python 3.10环境（已有）

### 4.2 最小可运行示例

- [ ] 创建 `specs/cfa/knowledge_state.table`
- [ ] 实现 `genKnowledgeState()` Generator函数
- [ ] 编写 CMakeLists.txt
- [ ] 编译 `cfa_extension.exe`
- [ ] 手动加载测试：`osqueryi --extension=cfa_extension.exe`
- [ ] 执行SQL查询验证：`SELECT * FROM knowledge_state;`

### 4.3 IPC通信验证

- [ ] 启动 `cfa_extension_server.py`
- [ ] C++ Generator通过Socket调用Python
- [ ] 验证JSON数据传输正确性
- [ ] 测试延迟（目标<50ms）

### 4.4 CFA GUI集成

- [ ] 修改 `_gui_server.py` 添加SQL查询接口
- [ ] 实现定时查询循环（1秒间隔）
- [ ] GUI仪表盘显示知识库状态
- [ ] 告警机制（integrity=CONTAMINATED时弹窗）

---

## 五、常见问题与解决方案

### Q1: 编译时找不到osquery头文件
**A**: 确保正确设置 `OSQUERY_SDK_PATH` 环境变量或在CMake中指定路径。

### Q2: Windows Named Pipe权限错误
**A**: 以管理员权限运行，或修改Pipe安全描述符允许普通用户访问。

### Q3: IPC通信超时
**A**: 检查Python服务是否启动，Socket路径是否正确，防火墙是否阻止。

### Q4: 查询结果缓存不生效
**A**: 确保 `.table` 定义中设置了 `cacheable=True`，且查询包含约束条件。

---

## 六、总结与建议

### 6.1 技术路线选择

**推荐方案**：Python Extension Server + C++ IPC调用
- ✅ 避免修改osquery核心C++代码
- ✅ Python侧可快速迭代（FCG/ChromaDB逻辑）
- ✅ C++侧仅负责IPC通信，代码量少
- ✅ 跨平台兼容性好（Windows Named Pipe / Unix Socket）

**备选方案**：纯C++ Extension
- ❌ 需要移植FCG/ChromaDB到C++
- ❌ 编译复杂度高
- ✅ 性能最优（无IPC开销）

### 6.2 下一步行动

1. **本周**：完成最小可运行示例（硬编码测试数据）
2. **下周**：实现IPC通信，对接Python FCG引擎
3. **第3周**：CFA GUI集成，完成Phase 1闭环

---

**文档版本**：v1.0  
**最后更新**：2026-05-28 02:15  
**作者**：CFA Agent Team
