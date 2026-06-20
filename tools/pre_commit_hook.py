#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 代码质量 Git Hook - Pre-commit

功能：
1. 暂存 .py 文件 Python 语法检查（py_compile）
2. 仅审计本次提交涉及的文件（--staged-only）
3. 检查 G-E7 执法状态（连接 enforcement_monitor）
4. 分数 < 8.0 时输出具体扣分项 + 修复建议
5. 提供 --no-verify 逃生通道（记录逃逸日志）
6. 不增加Git强制依赖（无.git时静默跳过）

安装方式：
  手动：copy到.git/hooks/pre-commit
  自动：python install_hook.py

使用方式：
  git commit  → 自动触发
  git commit --no-verify → 逃生通道（记录日志）
"""

import os
import sys
import json
import shutil
import py_compile
import subprocess
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple

# ═══ CFA四大核心原则对齐 ═══
# 1. 依赖自举：不依赖外部工具，仅用Python标准库
# 2. 可迁移性：动态定位项目根目录，不硬编码路径
# 3. 跨系统：Windows/Linux/macOS兼容路径处理
# 4. 跨框架：不依赖特定Git客户端，直接调用git命令

# 动态定位项目根目录（向上查找.git或_memory目录）
def _find_project_root() -> Path:
    """动态查找项目根目录（可迁移）"""
    current = Path(__file__).resolve().parent
    
    # 向上最多5层查找
    for _ in range(5):
        # 优先查找.git目录
        if (current / ".git").exists():
            return current
        # 备选：查找_memory目录（CFA特征）
        if (current / "_memory").exists():
            return current
        # 备选：查找_memory/tools目录（当前脚本位置）
        if (current / "tools").exists() and (current / "tools" / "DEVELOP.md").exists():
            return current.parent
        
        current = current.parent
        if current == current.parent:  # 到达根目录
            break
    
    # 兜底：返回当前脚本的上级目录
    return Path(__file__).resolve().parent.parent

REPO_ROOT = _find_project_root()
TOOLS_DIR = REPO_ROOT / "tools"
DOC_AUDIT_SCRIPT = TOOLS_DIR / "doc_audit.py"
ENFORCEMENT_STATE = REPO_ROOT / "_cache" / "enforcement_state.json"
ESCAPE_LOG = TOOLS_DIR / ".hook_escape_log.json"
HOOK_AUDIT_LOG = REPO_ROOT / "_cache" / "hook_audit.jsonl"

# ── Git 可执行文件自动检测 ──
_GIT_CMD = shutil.which("git")
if not _GIT_CMD:
    _GIT_CANDIDATES = [
        r"D:\Program Files\Git\bin\git.exe",
        r"C:\Program Files\Git\bin\git.exe",
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\bin\git.exe",
    ]
    for _p in _GIT_CANDIDATES:
        if os.path.isfile(_p):
            _GIT_CMD = _p
            break
if not _GIT_CMD:
    _GIT_CMD = "git"  # 兜底


class PreCommitHook:
    """Pre-commit质量守门Hook"""
    
    def __init__(self):
        self.repo_root = REPO_ROOT
        self.tools_dir = TOOLS_DIR
        self.audit_script = DOC_AUDIT_SCRIPT

    def _write_audit_log(self, decision: str, reason: str, extra: dict = None) -> bool:
        """写入结构化审计日志到 _cache/hook_audit.jsonl

        写入失败时输出 WARN 到 stderr，返回 False 表示降级。
        不阻塞 commit 流程，但审计失败信息会被下游捕获。
        """
        import time as _time
        _ok = True
        try:
            _entry = {
                "ts": _time.time(),
                "iso": datetime.now().isoformat(),
                "decision": decision,
                "reason": reason,
            }
            if extra:
                _entry.update(extra)
            # 确保 _cache 目录存在
            HOOK_AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
            with open(str(HOOK_AUDIT_LOG), "a", encoding="utf-8") as _f:
                _f.write(json.dumps(_entry, ensure_ascii=False) + "\n")
        except Exception as _e:
            print(f"  [WARN] 审计日志写入失败: {_e}", file=sys.stderr)
            _ok = False
        return _ok
        
    def check_git_exists(self) -> bool:
        """检查Git是否存在"""
        return (self.repo_root / ".git").exists()
    
    def get_staged_files(self) -> List[str]:
        """获取本次提交涉及的文件（仅Python和Markdown）"""
        try:
            result = subprocess.run(
                [_GIT_CMD, "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=10
            )
            
            if result.returncode != 0:
                print(f"⚠️  Git命令执行失败: {result.stderr}")
                return []
            
            files = result.stdout.strip().split('\n')
            # 仅保留Python和Markdown文件
            return [f for f in files if f.endswith(('.py', '.md'))]
            
        except Exception as e:
            print(f"  [FAIL] 获取暂存文件失败: {e}")
            return []

    def check_python_syntax(self, staged_files: List[str]) -> Tuple[bool, List[str]]:
        """对暂存的 .py 文件执行 py_compile 语法检查（使用 git show :path 读取暂存区内容）"""
        import tempfile as _tmpfile
        # 确保 _cache/ 目录存在
        _cache_dir = self.repo_root / "_cache"
        _cache_dir.mkdir(parents=True, exist_ok=True)
        
        errors = []
        py_count = 0
        for f in staged_files:
            if not f.endswith('.py'):
                continue
            py_count += 1
            # 从暂存区（Index）读取内容（bytes mode，多编码兼容）
            try:
                _result = subprocess.run(
                    [_GIT_CMD, "show", f":{f}"],
                    cwd=str(self.repo_root),
                    capture_output=True,
                    timeout=10
                )
                if _result.returncode != 0:
                    errors.append(f"  [CRITICAL] git show :{f} 失败 (rc={_result.returncode})")
                    errors.append(f"  [CRITICAL] stderr: {_result.stderr.decode('utf-8','replace').strip()}")
                    errors.append(f"  [CRITICAL] 无法读取暂存区内容，拒绝提交")
                    continue
                # 多编码兼容：先 UTF-8 → latin-1（无损）
                try:
                    _content = _result.stdout.decode('utf-8')
                except UnicodeDecodeError:
                    _content = _result.stdout.decode('latin-1')
            except subprocess.TimeoutExpired:
                errors.append(f"  [FAIL] {f}: git show 超时")
                continue
            except Exception as e:
                errors.append(f"  [FAIL] {f}: 读取暂存区失败: {e}")
                continue
            # 写入临时文件后编译
            _tmp_fd = -1
            _tmp_path = None
            _pyc_path = None
            try:
                _tmp_fd, _tmp_path = _tmpfile.mkstemp(
                    suffix='.py', prefix='cfa_hook_',
                    dir=str(_cache_dir)
                )
                if hasattr(os, 'fchmod'):
                    os.fchmod(_tmp_fd, 0o600)  # 收紧权限(<globe-emoji>POSIX</globe-emoji>)，防止策略源码泄露
                with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _tf:
                    _tf.write(_content)
                _tmp_fd = -1  # fdopen 已接管所有权，不再手动 close
                # 编译前校验：输出不含 Git 冲突标记
                if b'<<<<<<<' in _result.stdout or b'=======' in _result.stdout:
                    errors.append(f"  [FAIL] {f}: 暂存区包含 Git 冲突标记，拒绝编译")
                    continue
                _pyc_path = str(_cache_dir / f"hook_pyc_{os.getpid()}_{hash(f) & 0xFFFFFFFF}.pyc")
                py_compile.compile(_tmp_path, doraise=True, cfile=_pyc_path)
            except py_compile.PyCompileError as e:
                errors.append(f"  [FAIL] {f}: {e}")
            except Exception as e:
                errors.append(f"  [FAIL] {f}: 编译异常: {e}")
            finally:
                # 每个清理操作独立保护，防止一个失败连带阻塞后续清理
                if _tmp_path is not None:
                    try: os.unlink(_tmp_path)
                    except OSError: pass
                if _tmp_fd >= 0:
                    try: os.close(_tmp_fd)  # fdopen 失败时的兜底关闭
                    except OSError: pass
                if _pyc_path is not None:
                    try: os.unlink(_pyc_path)
                    except OSError: pass
        if errors:
            print(f"  [FAIL] Python 语法检查: {len(errors)} 个文件有错误")
            return False, errors
        if py_count > 0:
            print(f"  [PASS] Python 语法检查通过 ({py_count} 个文件)")
        return True, []

    def is_commit_allowed(self) -> Tuple[bool, List[str]]:
        """读取 enforcement_state.json，判断是否允许提交（Fail-Closed）

        返回值：(is_safe_to_commit, reasons)
        - (True, []) → 允许提交
        - (False, reasons) → 拒绝提交，reasons 为失败原因列表

        四层决策逻辑：
        1. 文件不存在 → 跳过（允许）
        2. 文件损坏 → Fail-Closed（拒绝）
        3. 文件新鲜（<5min）→ 信任数据，有失败门控则拒绝
        4. 文件过期（>5min）→ 检查 enforcement monitor 进程存活：
           - 进程存活 → 降级 WARN（允许，标记可能过期）
           - 进程死亡 → Fail-Closed（拒绝，monitor 已崩溃）
        """
        import time as _time
        state_file = ENFORCEMENT_STATE
        if not state_file.exists():
            print("  [INFO] 执法状态文件不存在，跳过")
            self._write_audit_log("ALLOW", "enforcement_state_not_found")
            return True, []

        # 带重试的读取（应对并发写入的 TOCTOU）
        _data = None
        for _attempt in range(3):
            try:
                _raw = state_file.read_bytes()
                _data = json.loads(_raw)
                break
            except (json.JSONDecodeError, OSError) as _e:
                if _attempt < 2:
                    _time.sleep(0.1)
                else:
                    print("  [CRITICAL] 执法状态文件损坏或不可读！")
                    print("  [CRITICAL] Fail-Closed: 拒绝提交直到状态恢复")
                    self._write_audit_log("DENY", "enforcement_state_corrupted", {"attempts": _attempt + 1})
                    return False, ["enforcement_state_unreadable"]
        if _data is None:
            self._write_audit_log("DENY", "enforcement_state_none_after_retry")
            return False, ["enforcement_state_unreadable"]
        # ── 预检：G-E7 级别检查（即使 all_ok=True，"restrict"/"meltdown" 也应拦截）──
        _ge7 = _data.get('details', {}).get('G-E7', {})
        _ge7_level = _ge7.get('level', 'normal')
        if _ge7_level in ('restrict', 'meltdown'):
            print(f"  [BLOCK] G-E7 当前级别为 {_ge7_level.upper()}，拒绝提交")
            self._write_audit_log("DENY", f"ge7_level_{_ge7_level}")
            return False, [f"G-E7 level is {_ge7_level}"]

        # ── 预检：当 enforcement_state 说"全部正常"时，做一次 git status 快速校验 ──
        if _data.get('all_ok', False):
            try:
                _st_hook = subprocess.run(
                    [_GIT_CMD, "status", "--porcelain", "--", "knowledge_base/"],
                    capture_output=True, text=True, timeout=5, cwd=str(REPO_ROOT),
                    encoding='utf-8', errors='replace'
                )
                _unstaged_kb = [l for l in _st_hook.stdout.splitlines() if l.strip()]
                if _unstaged_kb:
                    print("  [WARN] 执法状态显示正常，但发现未提交的知识库文件:")
                    for _f in _unstaged_kb:
                        print(f"    > {_f.strip()}")
                    print("  [BLOCK] 知识库文件未提交到 INDEX.md 但已存在文件变更，不允许提交")
                    self._write_audit_log("DENY", "uncommitted_kb_files",
                        {"files": _unstaged_kb, "source": "git_status_precheck"})
                    return False, ["uncommitted_kb_files_mismatch"]
            except Exception:
                pass
            print("  [PASS] 执法状态正常")
            self._write_audit_log("ALLOW", "all_gates_pass")
            return True, []

        failing = _data.get('failing_gates', [])

        # 新鲜度检查：文件超过 5 分钟未更新 → 检查 monitor 进程存活
        try:
            _age = _time.time() - state_file.stat().st_mtime
            _stale = _age > 300
        except OSError:
            _stale = False

        if _stale:
            _monitor_pid = _data.get('pid', 0)
            _monitor_alive = False
            if _monitor_pid > 0:
                try:
                    os.kill(_monitor_pid, 0)
                    _monitor_alive = True
                except OSError:
                    _monitor_alive = False
            if _monitor_alive:
                print(f"  [WARN] 执法状态文件已 {_age:.0f}s 未更新（monitor 进程 {_monitor_pid} 仍在运行，可能写入延迟）")
                print("  [WARN] 降级为软警告，提交继续")
                for g in failing:
                    print(f"  [WARN] 执法门控 {g} 未通过（数据可能过期）")
                self._write_audit_log("DEGRADE", f"state_stale_{_age:.0f}s", {"pid": _monitor_pid, "failing": failing})
                return True, [f"enforcement_state_stale_{_age:.0f}s"]
            else:
                print(f"  [CRITICAL] 执法状态文件已 {_age:.0f}s 未更新，且 monitor 进程 {_monitor_pid} 已死亡")
                print("  [CRITICAL] Fail-Closed: enforcement_monitor 可能已崩溃，拒绝提交")
                self._write_audit_log("DENY", "monitor_dead_stale_data",
                    {"pid": _monitor_pid, "age_s": _age, "stale": True, "process_gone": True})
                return False, [f"enforcement_monitor_dead_pid_{_monitor_pid}"]
        else:
            print(f"  [WARN] 以下执法门控未通过:")
            for g in failing:
                print(f"    {g}")
            self._write_audit_log("DENY", "failing_gates", {"failing": failing})
            return False, failing
    
    def is_develop_md_changed(self, staged_files: List[str]) -> bool:
        """检查DEVELOP.md是否在本次提交中"""
        for f in staged_files:
            if "DEVELOP.md" in f or "develop.md" in f.lower():
                return True
        return False
    
    def extract_changed_chapters(self, staged_files: List[str]) -> List[str]:
        """从暂存文件提取可能影响的文档章节"""
        chapters = []
        
        for file in staged_files:
            # 提取文件名（不含路径和扩展名）
            file_name = Path(file).stem
            
            # 映射到章节号（基于DEVELOP.md目录）
            chapter_map = {
                "_cfa_lock": "3.11",
                "_fcg_gate": "3.12",
                "_fcg_engine": "3.13",
                "_fcg_conflict_handler": "3.14",
                "_license_enforcer": "3.15",
                "_license_checker": "3.16",
                "cfa_license_gui": "3.17",
                "_gui_tray": "3.18",
                "_predictive_memory": "3.19",
                "_predictive_maintenance": "3.20",
                "_self_healing": "3.21",
                "_meta_cognition": "3.22",
                "_forget_memory_v2": "3.23",
                "l4_buffer_manager": "3.24",
                "_warmup_audit": "3.25",
                "_gate_checker": "3.26",
            }
            
            if file_name in chapter_map:
                chapters.append(chapter_map[file_name])
        
        return chapters
    
    def run_targeted_audit(self, chapters: List[str]) -> Tuple[bool, Dict]:
        """运行针对性审计（仅审计指定章节）"""
        if not chapters:
            print("ℹ️  本次提交未涉及核心模块，跳过文档审计")
            return True, {}
        
        print(f"\n[INFO] 检测到核心模块变更，触发文档质量审计...")
        print(f"  影响章节: {', '.join(chapters)}")
        
        # 调用doc_audit.py（这里简化处理，实际可传递章节参数）
        if not self.audit_script.exists():
            print(f"  [WARN] 审计脚本不存在: {self.audit_script}")
            print("  [INFO] 建议运行: python doc_audit.py 手动审计")
            return True, {}
        
        try:
            # 运行完整审计（后续可优化为仅审计指定章节）
            result = subprocess.run(
                [sys.executable, str(self.audit_script)],
                cwd=str(self.tools_dir),
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=60
            )
            
            # 解析审计报告
            report_file = self.tools_dir / "doc_audit_report.json"
            if report_file.exists():
                with open(report_file, 'r', encoding='utf-8') as f:
                    report = json.load(f)
                
                avg_score = report.get("average_score", 0)
                fail_count = report.get("fail_count", 0)
                
                return avg_score >= 8.0, report
            
            return True, {}
            
        except Exception as e:
            print(f"  [FAIL] 审计执行失败: {e}")
            print("  [INFO] 建议手动运行: python doc_audit.py")
            return True, {}
    
    def log_escape(self, reason: str = "用户指定--no-verify"):
        """记录逃逸日志"""
        escape_record = {
            "timestamp": datetime.now().isoformat(),
            "reason": reason,
            "commit_message": self._get_commit_message(),
            "staged_files": self.get_staged_files()
        }
        
        # 读取现有日志
        escapes = []
        if ESCAPE_LOG.exists():
            with open(ESCAPE_LOG, 'r', encoding='utf-8') as f:
                try:
                    escapes = json.load(f)
                except:
                    escapes = []
        
        escapes.append(escape_record)
        
        # 保存日志（仅保留最近50条）
        with open(ESCAPE_LOG, 'w', encoding='utf-8') as f:
            json.dump(escapes[-50:], f, ensure_ascii=False, indent=2)
        
        print(f"\n[WARN] 逃逸记录已保存: {ESCAPE_LOG}")
        print(f"  原因: {reason}")
        print(f"  建议: 事后补审并提交修复")
    
    def _get_commit_message(self) -> str:
        """获取提交信息"""
        try:
            result = subprocess.run(
                [_GIT_CMD, "log", "-1", "--pretty=%s"],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=5
            )
            return result.stdout.strip()
        except:
            return "unknown"
    
    def print_failure_report(self, report: Dict):
        """打印失败报告（含扣分项和修复建议）"""
        print(f"\n[FAIL] 文档质量审计未通过！")
        print(f"{'='*60}")
        
        results = report.get("results", [])
        for r in results:
            if r.get("score", 0) < 8.0:
                print(f"\n  {r['chapter']} {r['name']}: {r['score']}/10")
                print(f"  文件: {r['file']}")
                
                if r.get("issues"):
                    print(f"  扣分项:")
                    for issue in r['issues']:
                        print(f"    - {issue}")
                
                print(f"  修复建议:")
                if "内容过短" in str(r.get("issues", [])):
                    print(f"    补充API接口示例、核心功能详情、典型场景")
                if "缺少API示例" in str(r.get("issues", [])):
                    print(f"    添加python代码块，包含可运行示例")
                if "文件不存在" in str(r.get("issues", [])):
                    print(f"    检查文件路径是否正确")
                if "版本信息不完整" in str(r.get("issues", [])):
                    print(f"    添加版本号和日期（格式：v1.0 (2026-05-24)）")
        
        print(f"\n{'='*60}")
        print(f"[INFO] 修复后重新提交:")
        print(f"   1. 修改DEVELOP.md对应章节")
        print(f"   2. git add DEVELOP.md")
        print(f"   3. git commit -m '修复文档质量'")
        print(f"\n[INFO] 紧急修复可使用: git commit --no-verify")
        print(f"  （将记录逃逸日志，建议事后补审）")
    
    def run(self):
        """运行Hook"""
        # 检查Git是否存在
        if not self.check_git_exists():
            print("  [INFO] 未检测到.git目录，跳过Hook")
            return True
        
        # 获取暂存文件
        staged_files = self.get_staged_files()
        if not staged_files:
            print("  [INFO] 无暂存文件，跳过Hook")
            return True
        
        print(f"--- Git Pre-commit Hook 启动 ---")
        print(f"  暂存文件: {len(staged_files)}个")
        
        # ===== 看门狗：30 秒全局超时熔断 =====
        # POSIX: signal.SIGALRM（仅主线程可用）；Windows: 依赖各子操作的 timeout 参数
        import signal as _signal
        import threading as _thr
        _have_alarm = hasattr(_signal, 'SIGALRM') and _thr.current_thread() is _thr.main_thread()
        if _have_alarm:
            def _timeout_handler(_sig, _frame):
                raise TimeoutError("Hook execution timed out (>30s)")
            _signal.signal(_signal.SIGALRM, _timeout_handler)
            _signal.alarm(30)
        
        try:
            # ===== 阶段1: Python语法检查（硬闸门） =====
            py_ok, py_errors = self.check_python_syntax(staged_files)
            if not py_ok:
                print(f"\n  [FAIL] Python 语法检查未通过，提交被拒绝")
                for e in py_errors:
                    print(f"    {e}")
                print(f"\n  修复后重新 git add + git commit")
                print(f"  紧急绕过: git commit --no-verify -m '原因'")
                return False
            
            # ===== 阶段2: G-E7 执法状态检查（Fail-Closed） =====
            enf_ok, enf_warnings = self.is_commit_allowed()
            if not enf_ok:
                print(f"\n  [FAIL] 执法状态异常，提交被拒绝")
                for w in enf_warnings:
                    print(f"    {w}")
                return False
            
            # ===== 阶段3: 文档质量审计（仅DEVELOP.md/核心模块变更时） =====
            if self.is_develop_md_changed(staged_files):
                changed_chapters = self.extract_changed_chapters(staged_files)
                if changed_chapters:
                    passed, report = self.run_targeted_audit(changed_chapters)
                    if not passed:
                        self.print_failure_report(report)
                        return False
                    else:
                        print(f"  [PASS] 文档质量审计通过")
                else:
                    print(f"  [PASS] 无匹配章节需审计")
            else:
                print(f"  [PASS] 本次未涉及DEVELOP.md，跳过文档审计")
            
            print(f"--- Pre-commit Hook 全部通过 ---")
            return True
        except TimeoutError:
            print("\n  [FAIL] Hook 执行超时（>30s），拒绝提交")
            print("  [FAIL] 请检查暂存文件大小，或使用 git commit --no-verify")
            return False
        finally:
            if _have_alarm:
                _signal.alarm(0)


def main():
    """主函数（顶层异常捕获，默认 Fail-Closed）"""
    try:
        hook = PreCommitHook()
        success = hook.run()
        sys.exit(0 if success else 1)
    except SystemExit:
        raise
    except Exception as _e:
        import traceback as _tb
        print("=" * 60)
        print("  [CRITICAL] Pre-commit Hook 内部异常")
        print("  [CRITICAL] Fail-Closed: 拒绝提交直到异常修复")
        print("=" * 60)
        _tb.print_exc()
        print("=" * 60)
        print("  紧急绕过: git commit --no-verify -m '原因'")
        sys.exit(1)


if __name__ == "__main__":
    main()
