# -*- coding: utf-8 -*-
"""修 v9.1: 2 MUST (v17)"""
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    doc = f.read()

changes = []

# === MUST-1 (Q1-01): F0 carry residue handling after loop ===
# Find the return statement after the while loop in F0
old_return = '''    # 最终返回，限制条数
    return result[:_limit]'''
new_return = '''    # 循环结束后处理残留 _carry（Q1-01 resolved）
    if _carry and len(result) < _limit:
        try:
            _line = _carry.decode('utf-8').strip()
            if _line:
                _rec = json.loads(_line)
                if "seq" in _rec and "datetime" in _rec:
                    if not any(r.get("seq") == _rec.get("seq") for r in result):
                        result.append(_rec)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            pass  # 残留 carry 无法解析为合法记录，静默丢弃
    # 最终返回，限制条数
    return result[:_limit]'''
if old_return in doc:
    doc = doc.replace(old_return, new_return, 1)
    changes.append("Q1-01: F0 carry residue handling")
else:
    # Try without the comment
    old_return2 = '''    # 最终返回，限制条数
    return result[:_limit]'''
    if old_return2 in doc:
        doc = doc.replace(old_return2, new_return, 1)
        changes.append("Q1-01: F0 carry residue handling (variant)")
    else:
        changes.append("Q1-01: NOT FOUND")

# === MUST-2 (Q2-02): F8 E2E ===
# Fix Step 5 SKIP to return exit code 2
old_skip = '''if not exist "%TMPDIR%\\.git\\hooks\\pre-commit" (
    echo [SKIP] Step 5: Hook not installed yet — skip functional test
    echo [WARN] Install hook with F3 first
    goto :step5_done
)'''
new_skip = '''if not exist "%TMPDIR%\\.git\\hooks\\pre-commit" (
    echo [WARN] Step 5: Hook not installed — run F3 first
    echo [SKIP] Step 5 SKIPPED — partial pass
    exit /b 2
)'''
if old_skip in doc:
    doc = doc.replace(old_skip, new_skip, 1)
    changes.append("Q2-02: F8 Step 5 SKIP exit code 2")
else:
    changes.append("Q2-02: SKIP block NOT FOUND")

# Also update the summary at the end of F8 section
old_echo = '''echo ===== F8 E2E All Steps Passed ====='''
new_echo = '''echo ===== F8 E2E All Steps Passed =====
exit /b 0'''
if old_echo in doc:
    doc = doc.replace(old_echo, new_echo, 1)
    changes.append("Q2-02: F8 final exit code")

# Update the install_hook reference - change from copy method to install_hook.py
old_install = '''REM Install hook from repo
copy "%ROOT%\\.git\\hooks\\pre-commit" "%TMPDIR%\\.git\\hooks\\pre-commit" >nul 2>&1
if not exist "%TMPDIR%\\.git\\hooks\\pre-commit" ('''
new_install = '''REM Install hook via install_hook.py (path-correct)
"%PY%" -c "
import sys; sys.path.insert(0, '%ROOT%')
from tools.install_git_hooks import install_hooks
install_hooks('%TMPDIR%\\.git')
" >nul 2>&1
if not exist "%TMPDIR%\\.git\\hooks\\pre-commit" ('''
if old_install in doc:
    doc = doc.replace(old_install, new_install, 1)
    changes.append("Q2-02: F8 use install_hook.py")

# Save
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'w', encoding='utf-8') as f:
    f.write(doc)

print("Changes made:")
for c in changes:
    print(f"  {c}")
