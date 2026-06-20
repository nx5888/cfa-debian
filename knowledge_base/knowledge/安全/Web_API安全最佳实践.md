# Web API安全最佳实践
> **来源**: CFA研究汇编  
> **类别**: security（安全）  
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要
保护Web API需要多层防御——速率限制、输入验证、CORS加固、身份验证令牌管理、CSRF/XSS防护、安全标头和内容安全策略（CSP, Content Security Policy）。这些实践直接适用于CFA的`_gui_server.py` FastAPI应用程序。

## 内容
### 速率限制
- **策略**：每个IP使用令牌桶或滑动窗口算法。在T秒内允许X个请求，之后进行指数退避
- **粒度**：按端点（POST敏感端点：更低限制）、按IP（避免NAT背后的共享IP节流）
- **标头**：每个响应返回`X-RateLimit-Limit`、`X-RateLimit-Remaining`、`X-RateLimit-Reset`
- **响应**：HTTP 429，附带`Retry-After`标头和包含信息的JSON主体
- **FastAPI实现**：`slowapi`中间件或使用Redis/内存存储的自定义依赖项

### 输入验证
- **Pydantic模型**：为每个请求体定义严格模式；通过`model_config = {"extra": "forbid"}`拒绝未知字段
- **路径/查询参数**：使用`Path()`和`Query()`约束进行验证（最小/最大长度、正则表达式模式）
- **文件上传**：限制文件类型（检查MIME + 扩展名 + 魔数Magic Bytes）、最大大小（如10MB）、使用杀毒软件/ClamAV扫描
- **禁止eval/动态执行**：绝不将用户输入传递给`eval()`、`exec()`、`__import__()`或动态SQL
- **空白/编码处理**：去除控制字符；拒绝格式错误的Unicode（过长序列、代理项）

### CORS配置
- **原则**：默认拒绝——仅允许特定源，不允许`*`
- **凭据**：使用`allow_credentials=True`时，`allow_origins`必须明确指定（不能为`*`）
- **方法**：仅限所需方法（`GET`、`POST`，极少使用`DELETE`）
- **暴露标头**：最小化暴露标头；仅`Content-Type`、`Authorization`、`X-Requested-With`
- **预检缓存**：`Access-Control-Max-Age`减少OPTIONS调用次数（3600秒为合理值）
- **FastAPI**：`CORSMiddleware`配合来自配置的明确`allow_origins`列表

### 身份验证令牌
- **JWT**：短有效期（15-30分钟访问令牌）；使用`access` + `refresh`令牌模式
- **存储方式**：浏览器客户端使用HTTP-only、Secure、SameSite=Strict的Cookie；API客户端使用Authorization标头
- **轮换机制**：刷新令牌每次使用时应轮换（旧令牌失效，发放新令牌）
- **撤销机制**：维护令牌黑名单（JTI, JWT ID）；密码变更时清除
- **算法**：使用RS256或ES256并配以独立签名密钥；绝不使用`alg: none`

### CSRF / XSS防护
- **CSRF令牌**：对更改状态的请求（POST、PUT、DELETE）必需；令牌与会话绑定
- **SameSite Cookie**：`SameSite=Strict`防止跨站点Cookie；`Lax`用于安全的跨站点GET请求
- **Content-Type检查**：API对于POST端点应拒绝没有正确JSON Content-Type的请求
- **XSS防护**：在响应中转义所有用户可控数据（HTML、JSON、URL参数）
- **CSP**：严格策略阻止内联脚本；使用nonce或基于哈希的脚本白名单

### 安全标头
| 标头 | 值 | 目的 |
|------|------|------|
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains` | 强制HTTPS |
| `X-Content-Type-Options` | `nosniff` | 防止MIME嗅探 |
| `X-Frame-Options` | `DENY` | 防止点击劫持 |
| `X-XSS-Protection` | `0` | 禁用传统XSS过滤器（现代CSP处理此问题） |
| `Content-Security-Policy` | 参见CSP章节 | 防止XSS和数据注入 |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | 控制引荐者泄露 |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | 限制浏览器功能 |

### 内容安全策略（CSP, Content Security Policy）
- **默认**：`default-src 'self'`——仅允许同源资源
- **脚本**：`script-src 'self'`配合nonce或哈希用于内联脚本；避免使用`'unsafe-inline'`
- **样式**：`style-src 'self' 'unsafe-inline'`仅当内联样式无法避免时使用
- **图片**：`img-src 'self' data:`用于内联图片；限制外部源
- **连接**：`connect-src 'self'`用于XHR/WebSocket；明确添加API端点
- **报告**：添加`report-uri`或`report-to`用于CSP违规监控
- **评估**：在强制执行前使用`Content-Security-Policy-Report-Only`进行测试

## 对CFA的适用性
- `_gui_server.py`使用`CORSMiddleware`——验证源是明确的，不是通配符；仪表板访问应仅限于localhost
- 对`/api/agent/config`、`/api/security/*`、`/api/baseline/export`端点实施速率限制，防止滥用
- 所有POST端点必须使用Pydantic模型，设置`forbid`额外字段；优雅地拒绝格式错误的JSON
- 在仪表板审批流程中使用JWT进行会话管理（`/api/approve/*`）；短生命周期令牌配合HTTP-only Cookie
- 通过FastAPI中间件在每个响应上应用CSP和安全标头；先用报告模式（Report-Only）测试
- 为HTML GUI仪表板提供CSRF保护——表单包含后端验证的隐藏CSRF令牌
- CORS限制为仅`localhost`源；CFA GUI和API按设计应共同部署

## 参考资料
- OWASP REST安全速查表
- FastAPI CORS文档：https://fastapi.tiangolo.com/tutorial/cors/
- Mozilla Web安全指南：https://infosec.mozilla.org/guidelines/web_security
- 《API安全实战》—— Neil Madden (Manning出版社)
- CSP评估工具：https://csp-evaluator.withgoogle.com/
