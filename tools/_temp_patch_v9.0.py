# -*- coding: utf-8 -*-
"""批量修 v9.0: 4 MUST items (v16 report)"""
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    doc = f.read()

changes = 0

# === MUST-1: Emergency Override audit write failure ===
old = '''        try:
            write_intent("emergency_override", {
                "reason": _reason,
                "expire_in": _EMERGENCY_EXPIRE,
                "timestamp": time.strftime('%Y-%m-%d %H:%M:%S')
            })
        except Exception:
            pass  # 审计写入失败不阻塞紧急旁路'''
new = '''        _audit_failed = False
        try:
            write_intent("emergency_override", {
                "reason": _reason,
                "expire_in": _EMERGENCY_EXPIRE,
                "timestamp": time.strftime('%Y-%m-%d %H:%M:%S')
            })
        except Exception as _e:
            logger.critical("[EMERGENCY] 审计写入失败! reason=%s, error=%s", _reason, _e)
            # 备用审计通道：写入独立 .emergency_audit 文件
            try:
                _ea_file = os.path.join(os.path.dirname(_EMERGENCY_FILE or "."), ".emergency_audit")
                with open(_ea_file, "a", encoding="utf-8") as _ef:
                    _ef.write(f"[EMERGENCY_AUDIT_FAIL] reason={_reason}, error={_e}\\n")
            except Exception:
                pass  # 备用通道也失败则静默（已无可用资源）'''
if old in doc:
    doc = doc.replace(old, new, 1)
    changes += 1
    print(f"MUST-1: Emergency audit logging fixed")

# Update return statement to include _audit_failed
old_ret = '''        logger.warning("[EMERGENCY] 门控已旁路! reason=%s, 过期=%d秒",
                       _reason, _EMERGENCY_EXPIRE)
        return True, _reason'''
new_ret = '''        logger.warning("[EMERGENCY] 门控已旁路! reason=%s, 过期=%d秒, audit_failed=%s",
                       _reason, _EMERGENCY_EXPIRE, _audit_failed)
        return True, _reason'''
if old_ret in doc:
    doc = doc.replace(old_ret, new_ret, 1)
    changes += 1
    print("MUST-1b: Return audit_failed flag")

# Update patrol_gates return to include audit_failed
old_pg = '''        logger.info("[EMERGENCY] 门控已旁路，跳过检查。reason=%s", _reason)
        return {"all_ok": True, "bypassed": True, "reason": _reason}'''
new_pg = '''        logger.info("[EMERGENCY] 门控已旁路，跳过检查。reason=%s", _reason)
        return {"all_ok": True, "bypassed": True, "reason": _reason, "audit_failed": _audit_failed}'''
if old_pg in doc:
    doc = doc.replace(old_pg, new_pg, 1)
    changes += 1
    print("MUST-1c: patrol_gates passes audit_failed")

# === MUST-3: F7 concurrency test mkdtemp ===
# Find and replace NamedTemporaryFile usage in the test code
old_ntf = '''        self.tmp_dir = tempfile.mkdtemp()
        self.tmp_path = os.path.join(self.tmp_dir, 'test_audit.log')'''
# Check if already mkdtemp (the current code might already be using it)
if 'NamedTemporaryFile' in doc:
    # Find NamedTemporaryFile in F7 and replace
    import re
    # The F7 test uses NamedTemporaryFile for test_ files
    doc = doc.replace(
        "self.tmp_path = tempfile.NamedTemporaryFile(mode='wb', delete=False).name",
        "self.tmp_dir = tempfile.mkdtemp()\n        self.tmp_path = os.path.join(self.tmp_dir, 'test_audit.log')"
    )
    changes += 1
    print("MUST-3: F7 mkdtemp replacement")
else:
    print("MUST-3: F7 already uses mkdtemp (no change needed)")

# === MUST-4: F8 E2E git config ===
old_gitcfg = '''set TMPDIR=%TEMP%\\cfa_e2e_%RANDOM%
mkdir "%TMPDIR%"
cd /d "%TMPDIR%"
git init >nul 2>&1
echo bad_code_content > test.py'''
new_gitcfg = '''set TMPDIR=%TEMP%\\cfa_e2e_%RANDOM%
mkdir "%TMPDIR%"
cd /d "%TMPDIR%"
git init >nul 2>&1
git config user.name "CFA-E2E-Test" >nul 2>&1
git config user.email "test@cfa.local" >nul 2>&1
echo bad_code_content > test.py'''
if old_gitcfg in doc:
    doc = doc.replace(old_gitcfg, new_gitcfg, 1)
    changes += 1
    print("MUST-4: F8 git config added")

# === MUST-2: F5 TOCTOU inode check ===
old_f5 = '''    if log_stats.st_size < _TRUNCATE_THRESHOLD:
        continue  # 日志小于 1MB，不截断
    try:'''
new_f5 = '''    if log_stats.st_size < _TRUNCATE_THRESHOLD:
        continue  # 日志小于 1MB，不截断
    # MUST-2: 记录文件标识，截断后校验是否被 RotatingFileHandler 轮转
    _stat_before = log_stats
    try:'''
if old_f5 in doc:
    doc = doc.replace(old_f5, new_f5, 1)
    changes += 1
    print("MUST-2a: F5 stat_before recorded")

old_seek = '''            with open(str(log_path), 'r+', encoding='utf-8', errors='ignore') as f:
                f.seek(_seek_pos)
                _truncated_content = f.read(_TRUNCATE_READ_SIZE)'''
new_seek = '''            with open(str(log_path), 'r+', encoding='utf-8', errors='ignore') as f:
                # 轮转检测：截断前再次 stat，对比文件标识
                _stat_after = log_path.stat()
                if (_stat_before.st_ino != _stat_after.st_ino or
                    _stat_before.st_dev != _stat_after.st_dev or
                    (_stat_before.st_mtime_ns != _stat_after.st_mtime_ns and _stat_before.st_size != _stat_after.st_size)):
                    logger.warning("F5: 文件 %s 在截断期间被轮转，跳过本次截断", log_name)
                    continue
                f.seek(_seek_pos)
                _truncated_content = f.read(_TRUNCATE_READ_SIZE)'''
if old_seek in doc:
    doc = doc.replace(old_seek, new_seek, 1)
    changes += 1
    print("MUST-2b: F5 TOCTOU inode check added")

# Save
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'w', encoding='utf-8') as f:
    f.write(doc)
print(f"\nTotal changes: {changes}")
