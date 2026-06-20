#!/usr/bin/env python3
# encoding: utf-8
"""
_auto_verify.py — CFA系统自动验证机制 v1.0
=============================================
每次会话启动时自动验证核心机制健康状态,发现故障后自动修复并推送报告。

功能:
  1. 向量化系统检查 - ChromaDB健康、索引覆盖率、优先级标记
  2. 四维评分系统检查 - 阈值正确性、分级逻辑、一票升L1机制
  3. FCG循环与闸门检查 - FCG脚本可用性、HOT_CACHE.md存在性
  4. 懒同步机制检查 - trigger_state.json更新、文件更新感知
  5. 自动修复引擎 - 根据故障类型自动执行修复
  6. HEARTBEAT.md推送 - 将故障报告推送给AI

用法:
  python _auto_verify.py --startup    # 启动时验证(默认)
  python _auto_verify.py --full       # 完整验证(包含耗时检查)
  python _auto_verify.py --report     # 仅显示上次报告

作者: 思雅
创建: 2026-05-22
"""

import sys
import os
import json
import time
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

# 导入许可证检查器
try:
    sys.path.insert(0, _mydir)
    from _license_checker import get_license_checker, AuthStatus, LicenseError
    from _license_enforcer import get_enforcer
    LICENSE_MODULE_AVAILABLE = True
except ImportError:
    LICENSE_MODULE_AVAILABLE = False

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "_cache"
HEARTBEAT_FILE = BASE_DIR.parent / "HEARTBEAT.md"
HEALTH_REPORT_FILE = CACHE_DIR / "health_report.json"


def log(msg: str):
    """带时间戳的日志输出"""
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


class CFAHealthChecker:
    """CFA系统健康检查器"""
    
    def __init__(self):
        self.base_dir = BASE_DIR
        self.cache_dir = CACHE_DIR
        self.license_checker = None
        self.license_status = None
        self.license_enforcer = None
        
        # 尝试验证许可证
        if LICENSE_MODULE_AVAILABLE:
            try:
                self.license_checker = get_license_checker()
                self.license_status = self.license_checker.verify_license()
                
                # 初始化强制执行器(防绕过)
                self.license_enforcer = get_enforcer()
                log(f"✅ 许可证强制执行器已初始化")
            except Exception as e:
                log(f"⚠️ 许可证验证失败: {e}")
                self.license_status = AuthStatus.NOT_FOUND
        
        self.results = {
            "version": "1.0",
            "timestamp": datetime.now().isoformat(),
            "status": "healthy",  # healthy/degraded/critical
            "license": {
                "available": LICENSE_MODULE_AVAILABLE,
                "status": self.license_status.value if self.license_status else "not_available",
                "tier": self.license_checker.tier if self.license_checker else "N/A",
                "error": self.license_checker.error_message if self.license_checker else ""
            },
            "summary": {
                "total_checks": 0,
                "passed": 0,
                "failed": 0,
                "repaired": 0
            },
            "systems": {
                "vectorization": {"status": "unknown", "checks": [], "failures": []},
                "scorer_4d": {"status": "unknown", "checks": [], "failures": []},
                "fcg_gates": {"status": "unknown", "checks": [], "failures": []},
                "lazy_sync": {"status": "unknown", "checks": [], "failures": []}
            },
            "repairs": []
        }
    
    # ════════════════════════════════════════════════════════════
    # 1. 向量化系统检查
    # ════════════════════════════════════════════════════════════
    
    def check_vectorization(self) -> Dict:
        """验证向量化系统健康"""
        log("检查向量化系统...")
        checks = [
            ("vector_db存在", self._check_vector_db_exists),
            ("ChromaDB可连接", self._check_chroma_connection),
            ("索引覆盖率>70%", self._check_index_coverage),
            ("high优先级标记正确", self._check_priority_tags),
        ]
        
        return self._run_checks("vectorization", checks)
    
    def _check_vector_db_exists(self) -> Tuple[bool, str]:
        """检查vector_db目录是否存在"""
        db_path = self.base_dir / "vector_db"
        if db_path.exists():
            file_count = len(list(db_path.glob("*.bin")))
            return True, f"vector_db存在({file_count}个文件)"
        return False, "vector_db目录缺失"
    
    def _check_chroma_connection(self) -> Tuple[bool, str]:
        """检查ChromaDB连接"""
        try:
            import chromadb
            db_path = self.base_dir / "vector_db"
            client = chromadb.PersistentClient(path=str(db_path))
            collection = client.get_or_create_collection(name="cfa_memory")
            count = collection.count()
            return count > 0, f"向量库正常({count}条)"
        except Exception as e:
            return False, f"ChromaDB不可用:{str(e)[:50]}"
    
    def _check_index_coverage(self) -> Tuple[bool, str]:
        """检查关联索引覆盖率"""
        try:
            sys.path.insert(0, str(self.base_dir / "tools"))
            from _auto_index import get_vector_db, load_assoc_index
            
            _, collection = get_vector_db()
            vector_count = collection.count()
            
            if vector_count == 0:
                return False, "向量库为空"
            
            assoc_index = load_assoc_index()
            unique_vids = len(set(assoc_index["mapping"].values()))
            coverage = unique_vids / max(vector_count, 1)
            
            if coverage >= 0.7:
                return True, f"索引覆盖率{coverage:.1%}"
            else:
                return False, f"索引覆盖率{coverage:.1%}(<70%)"
        except Exception as e:
            return False, f"索引检查失败:{str(e)[:50]}"
    
    def _check_priority_tags(self) -> Tuple[bool, str]:
        """检查high优先级标记是否正确"""
        try:
            import chromadb
            db_path = self.base_dir / "vector_db"
            client = chromadb.PersistentClient(path=str(db_path))
            collection = client.get_or_create_collection(name="cfa_memory")
            
            # 查询high优先级条目
            high_results = collection.get(where={"priority": "high"}, limit=10)
            high_count = len(high_results.get("ids", []))
            
            if high_count >= 10:  # 至少应该有10个high优先级条目
                return True, f"high优先级标记正确({high_count}条)"
            else:
                return False, f"high优先级条目过少({high_count}条)"
        except Exception as e:
            return False, f"优先级检查失败:{str(e)[:50]}"
    
    # ════════════════════════════════════════════════════════════
    # 2. 四维评分系统检查
    # ════════════════════════════════════════════════════════════
    
    def check_4d_scorer(self) -> Dict:
        """验证四维评分系统"""
        log("检查四维评分系统...")
        checks = [
            ("_importance_scorer.py存在", self._check_scorer_exists),
            ("L1阈值=0.6", self._check_l1_threshold),
            ("一票升L1机制存在", self._check_one_vote_l1),
            ("关键词白名单包含核心词", self._check_keyword_whitelist),
        ]
        
        return self._run_checks("scorer_4d", checks)
    
    def _check_scorer_exists(self) -> Tuple[bool, str]:
        """检查评分器脚本是否存在"""
        scorer_file = self.base_dir / "tools" / "_importance_scorer.py"
        if scorer_file.exists():
            return True, "_importance_scorer.py存在"
        return False, "_importance_scorer.py缺失"
    
    def _check_l1_threshold(self) -> Tuple[bool, str]:
        """检查L1阈值是否为0.6"""
        scorer_file = self.base_dir / "tools" / "_importance_scorer.py"
        if not scorer_file.exists():
            return False, "评分器文件不存在"
        
        content = scorer_file.read_text(encoding='utf-8')
        
        # 查找LEVEL_THRESHOLDS定义
        if '("L1", 0.6)' in content or "('L1', 0.6)" in content:
            return True, "L1阈值正确(0.6)"
        return False, "L1阈值不是0.6,可能被误改"
    
    def _check_one_vote_l1(self) -> Tuple[bool, str]:
        """检查一票升L1机制是否存在"""
        scorer_file = self.base_dir / "tools" / "_importance_scorer.py"
        if not scorer_file.exists():
            return False, "评分器文件不存在"
        
        content = scorer_file.read_text(encoding='utf-8')
        
        if "一票升L1" in content:
            return True, "一票升L1机制存在"
        return False, "一票升L1机制缺失"
    
    def _check_keyword_whitelist(self) -> Tuple[bool, str]:
        """检查关键词白名单是否包含核心词"""
        auto_index_file = self.base_dir / "tools" / "_auto_index.py"
        if not auto_index_file.exists():
            return False, "_auto_index.py不存在"
        
        content = auto_index_file.read_text(encoding='utf-8')
        
        # 检查关键专有名词
        required_words = ['思雅', 'BossR', 'CFA', '能动性']
        found_words = [w for w in required_words if w in content]
        
        if len(found_words) >= 3:
            return True, f"白名单包含核心词({len(found_words)}/{len(required_words)})"
        return False, f"白名单缺失核心词({len(found_words)}/{len(required_words)})"
    
    # ════════════════════════════════════════════════════════════
    # 3. FCG循环与闸门检查
    # ════════════════════════════════════════════════════════════
    
    def check_fcg_gates(self) -> Dict:
        """验证FCG循环与闸门"""
        log("检查FCG循环与闸门...")
        checks = [
            ("_fcg_gate.py存在", self._check_fcg_exists),
            ("HOT_CACHE.md存在", self._check_hot_cache_exists),
            ("_qwen_harness.py存在", self._check_qwen_harness),
            ("闸门配置完整", self._check_gate_config),
        ]
        
        return self._run_checks("fcg_gates", checks)
    
    def _check_fcg_exists(self) -> Tuple[bool, str]:
        """检查FCG闸门脚本"""
        fcg_file = self.base_dir / "tools" / "_fcg_gate.py"
        if fcg_file.exists():
            return True, "FCG闸门正常"
        return False, "_fcg_gate.py缺失"
    
    def _check_hot_cache_exists(self) -> Tuple[bool, str]:
        """检查HOT_CACHE.md是否存在"""
        hot_cache = self.cache_dir / "HOT_CACHE.md"
        if hot_cache.exists():
            return True, "HOT_CACHE.md存在"
        return False, "HOT_CACHE.md缺失,FCG循环无法写入L2缓存"
    
    def _check_qwen_harness(self) -> Tuple[bool, str]:
        """检查千问三问脚本"""
        harness_file = self.base_dir / "tools" / "_qwen_harness.py"
        if harness_file.exists():
            return True, "_qwen_harness.py存在"
        return False, "_qwen_harness.py缺失"
    
    def _check_gate_config(self) -> Tuple[bool, str]:
        """检查闸门配置完整性"""
        # 检查AGENTS.md中是否包含闸门相关规则
        agents_file = self.base_dir / "AGENTS.md"
        if not agents_file.exists():
            return False, "AGENTS.md不存在"
        
        content = agents_file.read_text(encoding='utf-8')
        gate_keywords = ["闸门", "G1", "G2", "G3", "意图审查", "方案审查"]
        found = [kw for kw in gate_keywords if kw in content]
        
        if len(found) >= 3:
            return True, f"闸门配置完整({len(found)}个标记)"
        return False, f"闸门配置不完整({len(found)}个标记)"
    
    # ════════════════════════════════════════════════════════════
    # 4. 懒同步机制检查
    # ════════════════════════════════════════════════════════════
    
    def check_lazy_sync(self) -> Dict:
        """验证懒同步机制"""
        log("检查懒同步机制...")
        checks = [
            ("_memory_trigger.py存在", self._check_trigger_exists),
            ("trigger_state.json可写", self._check_trigger_state),
            ("_vectorize_config.json有效", self._check_vectorize_config),
        ]
        
        return self._run_checks("lazy_sync", checks)
    
    def _check_trigger_exists(self) -> Tuple[bool, str]:
        """检查触发器脚本"""
        trigger_file = self.base_dir / "tools" / "_memory_trigger.py"
        if trigger_file.exists():
            return True, "_memory_trigger.py存在"
        return False, "_memory_trigger.py缺失"
    
    def _check_trigger_state(self) -> Tuple[bool, str]:
        """检查trigger_state.json"""
        state_file = self.cache_dir / "trigger_state.json"
        if not state_file.exists():
            return False, "trigger_state.json缺失"
        
        try:
            with open(state_file, 'r', encoding='utf-8') as f:
                state = json.load(f)
            last_check = state.get("last_check")
            if last_check:
                return True, f"最后检查:{last_check[:19]}"
            return False, "trigger_state.json为空"
        except Exception as e:
            return False, f"trigger_state.json损坏:{str(e)[:30]}"
    
    def _check_vectorize_config(self) -> Tuple[bool, str]:
        """检查向量化配置"""
        config_file = self.base_dir / "_vectorize_config.json"
        if not config_file.exists():
            return False, "_vectorize_config.json缺失"
        
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            sources = config.get("sources", [])
            enabled_count = sum(1 for s in sources if s.get("enabled", False))
            
            if enabled_count >= 5:
                return True, f"配置有效({enabled_count}个启用源)"
            return False, f"启用源过少({enabled_count}个)"
        except Exception as e:
            return False, f"配置损坏:{str(e)[:30]}"
    
    # ════════════════════════════════════════════════════════════
    # 通用检查执行器
    # ════════════════════════════════════════════════════════════
    
    def _run_checks(self, system_name: str, checks: List[Tuple[str, callable]]) -> Dict:
        """执行一组检查"""
        system_result = self.results["systems"][system_name]
        system_result["checks"] = []
        system_result["failures"] = []
        
        passed = 0
        failed = 0
        
        for check_name, check_fn in checks:
            self.results["summary"]["total_checks"] += 1
            
            try:
                success, message = check_fn()
                check_result = {
                    "name": check_name,
                    "status": "pass" if success else "fail",
                    "message": message
                }
                
                if success:
                    passed += 1
                    self.results["summary"]["passed"] += 1
                else:
                    failed += 1
                    self.results["summary"]["failed"] += 1
                    system_result["failures"].append({
                        "check": check_name,
                        "severity": "high" if "缺失" in message else "medium",
                        "message": message,
                        "repaired": False
                    })
                
                system_result["checks"].append(check_result)
                log(f"  {'✅' if success else '❌'} {check_name}: {message}")
            except Exception as e:
                failed += 1
                self.results["summary"]["failed"] += 1
                check_result = {
                    "name": check_name,
                    "status": "error",
                    "message": f"检查异常:{str(e)[:50]}"
                }
                system_result["checks"].append(check_result)
                system_result["failures"].append({
                    "check": check_name,
                    "severity": "high",
                    "message": f"检查异常:{str(e)[:50]}",
                    "repaired": False
                })
                log(f"  ⚠️ {check_name}: 检查异常")
        
        # 确定系统状态
        if failed == 0:
            system_result["status"] = "healthy"
        elif failed <= 1:
            system_result["status"] = "degraded"
        else:
            system_result["status"] = "critical"
        
        return system_result
    
    # ════════════════════════════════════════════════════════════
    # 自动修复引擎
    # ════════════════════════════════════════════════════════════
    
    def auto_repair_all(self):
        """尝试修复所有故障"""
        log("\n开始自动修复...")
        
        repair_map = {
            "索引覆盖率低": self._repair_reindex,
            "HOT_CACHE.md缺失": self._repair_hot_cache,
            "优先级标记错误": self._repair_priority_tags,
            "trigger_state.json缺失": self._repair_trigger_state,
            "trigger_state.json损坏": self._repair_trigger_state,
            "_memory_trigger.py缺失": self._repair_missing_script,
            "_importance_scorer.py缺失": self._repair_missing_script,
            "_fcg_gate.py缺失": self._repair_missing_script,
            "_qwen_harness.py缺失": self._repair_missing_script,
        }
        
        for system_name, system_data in self.results["systems"].items():
            for failure in system_data.get("failures", []):
                if failure.get("repaired"):
                    continue
                
                check_name = failure["check"]
                repair_fn = None
                
                # 查找匹配的修复函数
                for keyword, fn in repair_map.items():
                    if keyword in check_name or keyword in failure["message"]:
                        repair_fn = fn
                        break
                
                if repair_fn:
                    log(f"  修复: {check_name}")
                    try:
                        success = repair_fn(failure)
                        if success:
                            failure["repaired"] = True
                            self.results["summary"]["repaired"] += 1
                            self.results["repairs"].append({
                                "action": check_name,
                                "status": "success",
                                "detail": f"已自动修复{check_name}"
                            })
                            log(f"    ✅ 修复成功")
                        else:
                            log(f"    ❌ 修复失败")
                    except Exception as e:
                        log(f"    ⚠️ 修复异常:{str(e)[:50]}")
                else:
                    log(f"  ⚠️ 无自动修复策略: {check_name}")
    
    def _repair_reindex(self, failure: dict) -> bool:
        """修复:重新向量化"""
        try:
            cnx_script = self.base_dir / "tools" / "cnx_chroma.py"
            result = subprocess.run(
                [sys.executable, str(cnx_script), "--init"],
                capture_output=True, text=True, timeout=120,
                encoding='utf-8', errors='replace'
            )
            return result.returncode == 0
        except:
            return False
    
    def _repair_hot_cache(self, failure: dict) -> bool:
        """修复:创建HOT_CACHE.md"""
        try:
            hot_cache = self.cache_dir / "HOT_CACHE.md"
            hot_cache.parent.mkdir(parents=True, exist_ok=True)
            
            header = """# HOT_CACHE.md - L2 上下文缓存

> 由 FCG 循环自动维护,存储时效性较强的上下文信息。
> 每周通过 `hot_cache_manager.py scan` 进行升温/降温检查。

## 缓存条目

| 日期 | 内容摘要 | 级别 | 命中次数 |
"""
            hot_cache.write_text(header, encoding='utf-8')
            return True
        except:
            return False
    
    def _repair_priority_tags(self, failure: dict) -> bool:
        """修复:重新向量化核心文件以应用优先级"""
        try:
            cnx_script = self.base_dir / "tools" / "cnx_chroma.py"
            core_sources = ["AGENTS.md", "MEMORY.md", "PROFILE.md", "CHEATSHEET.md", "DEVELOP.md"]
            
            for src in core_sources:
                try:
                    subprocess.run(
                        [sys.executable, str(cnx_script), "--update-source", src],
                        capture_output=True, text=True, timeout=60,
                        encoding='utf-8', errors='replace'
                    )
                except:
                    pass
            return True
        except:
            return False
    
    def _repair_trigger_state(self, failure: dict) -> bool:
        """修复:重建trigger_state.json"""
        try:
            state_file = self.cache_dir / "trigger_state.json"
            state_file.parent.mkdir(parents=True, exist_ok=True)
            
            default_state = {
                "last_check": datetime.now().isoformat(),
                "file_hashes": {},
                "trigger_count": 0,
                "last_triggers": []
            }
            
            with open(state_file, 'w', encoding='utf-8') as f:
                json.dump(default_state, f, ensure_ascii=False, indent=2)
            return True
        except:
            return False
    
    def _repair_missing_script(self, failure: dict) -> bool:
        """修复:缺失脚本(需要用户确认,不自动修复)"""
        # 关键脚本缺失需要用户手动恢复,不能自动创建
        return False
    
    # ════════════════════════════════════════════════════════════
    # HEARTBEAT.md推送
    # ════════════════════════════════════════════════════════════
    
    def push_to_heartbeat(self):
        """将故障报告推送到HEARTBEAT.md"""
        # 收集所有未修复故障
        all_failures = []
        for system_name, system_data in self.results["systems"].items():
            for failure in system_data.get("failures", []):
                all_failures.append(failure)
        
        if not all_failures:
            return  # 无故障,不推送
        
        # 读取现有内容
        existing = HEARTBEAT_FILE.read_text(encoding='utf-8') if HEARTBEAT_FILE.exists() else "# HEARTBEAT.md\n\n# Keep this file empty (or with only comments) to skip heartbeat API calls.\n\n# Add tasks below when you want the agent to check something periodically.\n"
        
        # 构建警报区块
        unrepaired = [f for f in all_failures if not f.get("repaired")]
        repaired = [f for f in all_failures if f.get("repaired")]
        
        alert_block = f"\n## 🚨 CFA健康警报 ({self.results['timestamp'][:19]})\n\n"
        alert_block += f"**系统状态**: {self.results['status'].upper()}\n"
        alert_block += f"**故障数量**: {len(all_failures)}\n"
        alert_block += f"**已修复**: {len(repaired)}/{len(all_failures)}\n\n"
        
        if unrepaired:
            alert_block += "### 未修复故障\n"
            for failure in unrepaired:
                alert_block += f"- **{failure['check']}**: {failure['message']}\n"
                alert_block += f"  - 严重度: {failure['severity']}\n"
        
        if repaired:
            alert_block += "\n### 已自动修复\n"
            for failure in repaired:
                alert_block += f"- ✅ **{failure['check']}**: 已自动修复\n"
        
        alert_block += "\n---\n"
        
        # 插入到HEARTBEAT.md顶部(保留原有注释)
        lines = existing.split('\n')
        insert_pos = 0
        for i, line in enumerate(lines):
            if line.startswith('# HEARTBEAT'):
                insert_pos = i + 1
                break
        
        new_content = '\n'.join(lines[:insert_pos]) + '\n' + alert_block + '\n'.join(lines[insert_pos:])
        HEARTBEAT_FILE.write_text(new_content, encoding='utf-8')
        log(f"\n📤 已推送健康警报到HEARTBEAT.md")
    
    def clear_heartbeat_alerts(self):
        """清除HEARTBEAT.md中的历史警报"""
        if not HEARTBEAT_FILE.exists():
            return
        
        content = HEARTBEAT_FILE.read_text(encoding='utf-8')
        
        # 移除所有🚨 CFA健康警报区块
        lines = content.split('\n')
        cleaned_lines = []
        skip_block = False
        
        for line in lines:
            if '## 🚨 CFA健康警报' in line:
                skip_block = True
                continue
            elif skip_block and line.startswith('---'):
                skip_block = False
                continue
            elif not skip_block:
                cleaned_lines.append(line)
        
        HEARTBEAT_FILE.write_text('\n'.join(cleaned_lines), encoding='utf-8')
        log("🧹 已清除HEARTBEAT.md历史警报")
    
    # ════════════════════════════════════════════════════════════
    # 保存报告
    # ════════════════════════════════════════════════════════════
    
    def save_report(self):
        """保存健康报告到文件"""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        with open(HEALTH_REPORT_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.results, f, ensure_ascii=False, indent=2)
        
        log(f"\n💾 健康报告已保存: {HEALTH_REPORT_FILE}")
    
    # ════════════════════════════════════════════════════════════
    # 主流程
    # ════════════════════════════════════════════════════════════
    
    def run_startup_check(self):
        """执行启动时健康检查"""
        log("="*60)
        log("CFA系统健康检查启动")
        log("="*60)
        
        start_time = time.time()
        
        # 1. 执行四大系统检查
        self.check_vectorization()
        self.check_4d_scorer()
        self.check_fcg_gates()
        self.check_lazy_sync()
        
        # 2. 确定整体状态
        total_failed = self.results["summary"]["failed"]
        if total_failed == 0:
            self.results["status"] = "healthy"
        elif total_failed <= 2:
            self.results["status"] = "degraded"
        else:
            self.results["status"] = "critical"
        
        # 3. 自动修复
        if total_failed > 0:
            self.auto_repair_all()
        
        # 4. 保存报告
        self.save_report()
        
        # 5. 推送HEARTBEAT(仅在有故障时)
        if total_failed > 0:
            self.clear_heartbeat_alerts()  # 先清除旧警报
            self.push_to_heartbeat()
        
        # 6. 输出总结
        elapsed = time.time() - start_time
        log("\n" + "="*60)
        log(f"检查完成: 耗时{elapsed:.1f}s")
        log(f"状态: {self.results['status'].upper()}")
        log(f"通过: {self.results['summary']['passed']}/{self.results['summary']['total_checks']}")
        log(f"失败: {self.results['summary']['failed']}")
        log(f"已修复: {self.results['summary']['repaired']}")
        log("="*60)
        
        return self.results


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA系统自动验证机制")
    parser.add_argument("--startup", action="store_true", default=True, help="启动时验证(默认)")
    parser.add_argument("--full", action="store_true", help="完整验证(包含耗时检查)")
    parser.add_argument("--report", action="store_true", help="仅显示上次报告")
    
    args = parser.parse_args()
    
    if args.report:
        # 仅显示上次报告
        if HEALTH_REPORT_FILE.exists():
            with open(HEALTH_REPORT_FILE, 'r', encoding='utf-8') as f:
                report = json.load(f)
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print("无历史报告")
        return
    
    # 执行启动检查
    checker = CFAHealthChecker()
    results = checker.run_startup_check()
    
    # 如果有未修复故障,退出码为1
    unrepaired = sum(1 for sys_data in results["systems"].values() 
                     for f in sys_data.get("failures", []) 
                     if not f.get("repaired"))
    
    sys.exit(1 if unrepaired > 0 else 0)


if __name__ == "__main__":
    main()
