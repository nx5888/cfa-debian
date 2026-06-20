# 经验教训_量化TAB信号日志周期列添加与CSS布局修复_向量库清理_RTS独立合集_20260619

## 会话概要
- 时长: ~4小时（2026-06-19）
- 修复: 4大领域 12+ 项问题
- 文件: 8个（含模块和配置）

## 完成的工作

### 1. 信号日志表添加「周期」列
- agent-quant.html: 3个表（摘要/主分页/裁决信号）+ MD导出 添加周期列
- 数据源: signal-log API 的 data.period 字段（已有，前端未渲染）
- 修改: 表头grid + 数据行 grid + 数据渲染 + 导出

### 2. CSS布局修复
- 数据行grid列宽与表头不同步导致整列错位（11列vs12列）
- 序号列宽36→42px, 信号时间列宽100→112px
- 移除agent.html中hover时overflow:visible覆盖（列表总宽膨胀根因）

### 3. 信号日志缓存闪烁Bug修复
- loadRTSStatus()每10秒fetch limit=10覆盖_signalLogCache
- refreshSignalLog() fetch limit=2000追加覆盖
- 交替导致10↔2000闪烁，分页永远只有1页
- 修复: loadRTSStatus不再覆盖缓存，只更新摘要计数

### 4. 原始信号/裁决信号固定10行
- 裁决信号循环原无限制(arb.length)，改为Math.min(arb.length, 10)
- 超10行数据自然进入最近裁决记录表

### 5. 向量库清理
- _rts_vector_safety.get_chroma() 创建第二个PersistentClient实例
  → 与cnx_chroma全局单例冲突 → API 500
- 修复: 改为复用cnx_chroma.get_client()
- _vector_cleanup.scan_quant_vectors() 只用limit=10000
  → 33461条向量只扫前10000 → 遗漏量化向量
- 修复: 改为分页扫描(while offset循环)
- 结果: 清除2895条量化向量

### 6. RTS独立合集
- 仲裁结果从cfa_memory分离到专用rts_memory合集
- 修改: _rts_arbitration.py / _vector_cleanup.py / _gui_server.py
- 新增: clear_rts_collection() / count_rts_collection()
- 新增API: GET /api/vector/rts-stats / POST /api/vector/clear-rts
- UI新增: 清空RTS合集按钮

## 关键技术决策
- RTS数据独立合集(rts_memory)方便后期整集清空
- 向量清理的双重确认机制(confirmed=true)防止误操作
- ChromaDB客户端统一使用cnx_chroma单例（禁止第二次创建PersistentClient）

## 已踩的坑
- CSS grid-template-columns 数据行与表头必须同步修改（否则错位）
- _signalLogCache被loadRTSStatus频繁覆盖 → 分页/闪烁Bug
- ChromaDB limit=10000不够 → 大库需要分页
- 新建PersistentClient实例 → 'Chroma already exists with different settings'
- asyncio中执行同步Chromadb操作需run_in_executor避免阻塞
- 替换脚本 str.replace() 会吞字符、吃括号、破平衡——JS minified 函数肉眼无法逐处审查
  → renderSignalLog 大括号不平衡致 JS 崩溃、CSS 编辑多吞 }if(!page.length) 10 字符
  → 教训已写入 AGENTS_L0_DEV.md ⑥禁止替换脚本铁律

## 待办
- 重启start_gui.py使API端点生效
- RTS旧数据迁移（cfa_memory中的rts_sig_*数据可一次性迁到rts_memory）
