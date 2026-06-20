Proposal 1 修复清单（Q4 round 1 → round 2）：

1. [blocker] 新增 AGENTS.md 启动协议步骤 0.7（读 SESSION_CACHE.md 缓存对比 + 步骤 1-3 改为"缓存未命中时"加载）
2. [critical] 方案描述改为"三个启动协议文件"而非"所有enabled源" ← 已在 plan 中修
3. [critical] time.strftime 语法错误 → 检查确认实际代码双引号正确（false positive，是 diff 文件生成时的转义问题）
4. [major] _bootstrap.py 新增 --gen-session-cache 联动调用（update-source 之后执行）
5. [major] 文件大小 (st_size + 1023) // 1024 向上取整
6. [major] all_srcs 变量在 main() 中已定义，函数参数名冲突 → 重命名为 src_list
