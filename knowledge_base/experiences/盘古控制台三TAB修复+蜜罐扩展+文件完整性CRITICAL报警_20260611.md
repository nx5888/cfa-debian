# 盘古控制台三TAB修复 + 蜜罐扩展 + 文件完整性CRITICAL报警经验

> **日期**: 2026-06-11
> **分类**: 经验教训 (experiences)
> **重要性**: critical

## 摘要

本轮执行了盘古控制台全11TAB的全面检修，核心修复覆盖Process/Security/Hacking/Quant四个TAB的深层Bug，包括：

1. **Process TAB胶囊名渲染**——ull-status 返回混合类型数组（字符串/对象混合），	ypeof c === 'string' 检测解决渲染
2. **Security TAB 6处额外)});括号过剩**——传统|| {});模式修复不完整，= {});和{...'info'});同样产生多余闭括号
3. **Hacking TAB 2处括号过剩**——含1处假阳性恢复（ody:'{}'});是合法语句）
4. **Quant TAB async关键字缺失**——loadRTSStatus()未标记async，periodic reload异步调用的wait被静默吞掉

蜜罐系统从4端口扩展至25端口（含SSH/Telnet/RDP/SMB/Database等），并新增动态IPC范围49152-65535轮换机制。

文件完整性监控从旧式报警改为结构化JSON输出——删除触发CRITICAL报警，修改仅INFO，新增不报警，解决开发期误报问题。

## 关键发现

### 1. TAB串页/数据闪烁根因勘误

此前Qwen审计认为是"数据闪烁/TAB串页/JS静默崩溃"，实际根因链为：

`
HTML/JS语法错误（括号不平衡）
  → JS引擎解释时吞掉函数体
  → 函数未定义抛出TypeError（静默被空catch吞）
  → UI数据不更新（用户感知为"闪烁"）
  → 相邻TAB div被错误闭合导致内容溢出（感知为"串页"）
`

**修复方法不是加固代码韧性，而是修正括号平衡差。**

关键经验：括号扫描 diff=0 是充分但不必要条件。|| {}); 模式修完后可能还有 = {}); 模式。**修复后必须重新diff验证。**

### 2. Cache-Control中间件解决"升级后看不见修复"

用户重启服务器后仍看到旧版UI，根因是Chrome session restore直接从本地磁盘缓存读，不向服务器发请求。

**解决方案**：_gui_server.py 中 @app.middleware("http") 对 	ext/html 响应加 Cache-Control: no-cache, no-store, must-revalidate。

之后重启浏览器自动拉新版，不需要 Ctrl+F5。

### 3. _cfa_write.py Guard双轨制

.py 文件和 .html 文件的健康检查不同：
- .py：compile(content, path, 'exec') 语法检查
- .html：check_health() 结构检查（DOCTYPE/script平衡/函数数）

之前守卫对所有文件用HTML规则检查，导致合法Python代码被误拦截。

### 4. 蜜罐端口扩展设计决策

扩展方案避开低端口竞争（系统服务/权限问题），采用：
- **25个固定端口**（SSH/Telnet/FTP/SMB/RDP/Database等常见攻击目标）
- **10个动态IPC端口**（从49152-65535随机选取）
- **1小时自动轮换**（IPC范围端口）
- **绑定失败静默跳过**——不因某个端口被占用导致系统崩溃

### 5. 文件完整性报警分级

_file_watch.py --check 输出改为结构化JSON（首行JSON + 次行人类可读）：

`json
{"summary": {"added": N, "removed": M, "modified": K, "has_removals": true}}
`

cfa_agent.py 据此分级报警：
- 
emoved > 0 → CRITICAL报警+列出删除文件名
- modified > 0 (无删除) → INFO摘要
- dded > 0 (仅新增) → 完全静默（开发期正常噪声）

### 6. 网络基线建模

_baseline_learner.py 扩展 
ecord_from_system() 采集 psutil.net_connections() 数据：
- connections — ESTABLISHED 连接数
- unique_remote_ips — 远程IP去重数
- listening_ports — 监听端口数
- 
ew_conn_rate — 新增连接速率

这些字段自动进入 ShadowValidator 的动态评分（field list不硬编码）。

## 影响范围

| 组件 | 文件 | 影响 |
|------|------|------|
| GUI | gent-process.html | 胶囊名称显示正确，不再全部显示"未知" |
| GUI | gent-security.html | JS解析正常，安全Tab可加载 |
| GUI | gent-hacking.html | 蜜罐UI可操作 |
| GUI | gent-quant.html | 股票量化TAB周期性数据刷新正常 |
| GUI | _gui_server.py | 所有HTML页面的浏览器缓存机制修复 |
| Guard | _cfa_write.py | .py文件不再被误拦截 |
| Security | _honeypot.py | 25+10端口攻击面覆盖 |
| Security | self_awareness.json | 新增IPC配置项 |
| Monitoring | _file_watch.py | 结构化JSON输出，CRITICAL分级 |
| Monitoring | cfa_agent.py | 文件完整性报警逻辑重写 |
| Monitoring | _baseline_learner.py | 网络连接4字段自动采集 |

## 验证方法

- 所有TAB语法修复通过括号平衡验证（diff=0）
- Process/Quant TAB通过Playwright DOM读取+OCR双重验证
- Security/Hacking TAB通过Playwright JS错误归零验证
- 蜜罐扩展：通过process startup log确认25端口启动
