# REST API设计原则
> **来源**: Microsoft REST API指南、Google API设计指南、FastAPI最佳实践、CFA _gui_server.py
> **分类**: software_eng
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要

REST API设计原则确保一致、可维护和可发现的HTTP API。关键领域包括资源命名、HTTP方法语义、状态码使用、分页、错误响应格式、版本化策略和OpenAPI文档。CFA的FastAPI服务器（`_gui_server.py`）遵循这些原则。

## 内容

### 1. 资源命名

使用名词（而非动词）、复数形式和层次化路径。

```
# ✅ 好的做法
GET    /api/security/honeypot/ports
POST   /api/security/honeypot/toggle
GET    /api/baseline/export

# ❌ 坏的做法
GET    /api/getHoneypotPorts
POST   /api/toggleHoneypot
```

**CFA应用**: `_gui_server.py`中的所有端点都遵循`/api/`下基于名词的路径。

### 2. HTTP方法

| 方法 | 目的 | CFA示例 |
|--------|---------|-------------|
| GET | 检索 | `GET /api/security/honeypot/ports` |
| POST | 创建/操作 | `POST /api/security/honeypot/toggle` |
| PUT | 完全替换 | `PUT /api/agent/config` |
| PATCH | 部分更新 | — |
| DELETE | 删除 | — |

无法映射到CRUD的操作（如"toggle"或"deploy"）使用POST并在URL中包含动作动词。

### 3. 状态码

| 状态码 | 含义 | 使用时机 |
|------|---------|-------------|
| 200 | 成功 | 成功的GET、PUT、PATCH |
| 201 | 已创建 | 成功的POST（新资源） |
| 204 | 无内容 | 成功的DELETE |
| 400 | 错误请求 | 无效输入、验证失败 |
| 401 | 未授权 | 缺失/无效认证 |
| 403 | 禁止 | 有效认证但权限不足 |
| 404 | 未找到 | 资源不存在 |
| 409 | 冲突 | 状态冲突（例如重复） |
| 422 | 无法处理的实体 | 验证错误（FastAPI默认） |
| 429 | 请求过多 | 超过速率限制 |
| 500 | 服务器内部错误 | 未处理的服务器错误 |
| 503 | 服务不可用 | 临时维护 |

**CFA应用**: `_gui_server.py`返回200表示成功，400表示验证错误，404表示资源缺失。

### 4. 错误响应格式

所有端点统一的标准化错误格式：

```json
{
  "error": {
    "code": "HONEYPOT_NOT_FOUND",
    "message": "未找到端口6666的蜜罐配置",
    "details": {
      "port": 6666,
      "available_ports": [2222, 3333, 4444, 5555]
    }
  }
}
```

**CFA应用**: `_gui_server.py`中的错误响应使用一致的`{"error": {"code": ..., "message": ...}}`结构。

### 5. 分页

对于可能返回大量项目的列表端点：

```json
GET /api/baseline/export?page=2&per_page=50

响应：
{
  "data": [...],
  "pagination": {
    "page": 2,
    "per_page": 50,
    "total": 234,
    "total_pages": 5
  }
}
```

### 6. 版本化

为简单起见，优先使用URL前缀版本化：

```
/api/v1/security/honeypot/ports
/api/v2/security/honeypot/ports
```

CFA目前使用无版本的`/api/`路径。随着API的增长，建议迁移到`/api/v1/`。

### 7. OpenAPI文档

FastAPI自动生成OpenAPI规范。CFA在以下地址提供交互式文档：

```
GET /docs      → Swagger UI
GET /redoc     → ReDoc
GET /openapi.json → 原始规范
```

**CFA应用**: `_gui_server.py`在FastAPI应用中默认启用`docs_url="/docs"`。

## 最佳实践检查清单

- [ ] 仅使用HTTPS
- [ ] 无状态请求（无服务端会话）
- [ ] 幂等的PUT和DELETE
- [ ] 速率限制头（X-RateLimit-*）
- [ ] 为GUI来源配置CORS头
- [ ] 用于缓存的ETag或Last-Modified
- [ ] 每个响应中的请求ID用于追踪

## 对CFA的适用性

CFA的`_gui_server.py`作为仪表板、审批队列、基线导出和安全配置的主要REST API。遵循这些原则可确保17个以上端点的一致性，并通过OpenAPI/Swagger使API自文档化。

## 参考

- Microsoft REST API指南：https://github.com/microsoft/api-guidelines
- Google API设计指南：https://cloud.google.com/apis/design
- FastAPI文档：https://fastapi.tiangolo.com/
- CFA源码：`_gui_server.py`（FastAPI应用，端口8899）
