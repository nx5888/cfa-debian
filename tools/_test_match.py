import json

# 模拟告警监控数据
monitors = [
    {"name": "文档同步", "status": "critical", "hours_since": 51.7},
    {"name": "闸门守护进程", "status": "failed", "hours_since": 51.7},
]

# 白名单
_REPAIR_WHITELIST = {
    "detect_stale_tasks":  {"script": "_detect_stale_tasks.py", "timeout": 60, "auto": True, "args": []},
    "archive_tasks":       {"script": "_archive_tasks.py",      "timeout": 60, "auto": True, "args": []},
    "separate_overdue":    {"script": "_separate_overdue_tasks.py", "timeout": 60, "auto": True, "args": []},
    "auto_archive":        {"script": "_auto_archive.py",       "timeout": 60, "auto": True, "args": ["--auto"]},
    "gate_checker":        {"script": "_gate_checker.py",       "timeout": 30, "auto": True, "args": ["--auto"]},
    "fcg_gate":            {"script": "_fcg_gate.py",           "timeout": 30, "auto": True, "args": ["--auto"]},
    "auto_index":          {"script": "_auto_index.py",         "timeout": 60, "auto": True, "args": []},
    "lazy_sync":           {"script": "_lazy_sync.py",          "timeout": 120, "auto": True, "args": []},
    "sync_documents":      {"script": "_sync_documents.py",     "timeout": 60, "auto": True, "args": []},
    "hot_cache_loader":    {"script": "_hot_cache_loader.py",   "timeout": 60, "auto": True, "args": []},
    "gate_daemon":         {"script": "gate_daemon.py",         "timeout": 30, "auto": True, "args": ["--check"]},
    "cfamonitor":          {"script": "cfamonitor.py",          "timeout": 30, "auto": True, "args": ["--auto"]},
}

# 中文映射
_cn_map = {
    "智能任务清理": "detect_stale_tasks",
    "任务归档": "archive_tasks",
    "超期任务分离": "separate_overdue",
    "知识资产归档": "auto_archive",
    "闸门状态检查": "gate_checker",
    "FCG循环闸门": "fcg_gate",
    "文档同步": "sync_documents",
    "闸门守护进程": "gate_daemon",
    "自动索引": "auto_index",
    "懒同步向量化": "lazy_sync",
    "热缓存加载": "hot_cache_loader",
}

# 测试匹配逻辑
for m in monitors:
    name = m["name"]
    monitor_key = None
    
    # 方法1: 从白名单中查找
    for key, cfg in _REPAIR_WHITELIST.items():
        script_name = cfg["script"].replace("_", "").replace(".py", "")
        compare_name = name.replace(" ", "").lower()
        if script_name in compare_name or name in cfg.get("name", ""):
            monitor_key = key
            print(f"[方法1] {name} -> {monitor_key} (script: {cfg['script']})")
            break
    
    # 方法2: 直接匹配中文名
    if not monitor_key:
        monitor_key = _cn_map.get(name)
        if monitor_key:
            print(f"[方法2] {name} -> {monitor_key}")
    
    # 最终结果
    if monitor_key and monitor_key in _REPAIR_WHITELIST:
        cfg = _REPAIR_WHITELIST[monitor_key]
        print(f"  [OK] 匹配成功: {name} -> {monitor_key} (script: {cfg['script']}, auto: {cfg['auto']})")
    else:
        print(f"  [FAIL] 匹配失败: {name}, monitor_key={monitor_key}")
    
    print()
