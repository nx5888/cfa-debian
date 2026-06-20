#!/usr/bin/env python3
# encoding: utf-8
"""
_perception.py — CFA Agent 身体感知层
======================================
基于psutil实现系统状态感知：进程/端口/资源/基线偏移检测。

功能:
  - check_system_health(): CPU/内存/磁盘/端口快照
  - detect_anomalous_processes(): 异常进程检测
  - detect_anomalous_ports(): 未知端口监听检测
  - generate_baseline(): 生成资源消耗指纹
  - detect_baseline_drift(): 基线偏移检测

基线存储: _cache/perception_baseline.json

作者: 思雅
创建: 2026-05-31
"""

import os
import sys
import time
import json
import logging
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

logger = logging.getLogger('cfa_agent.perception')

# 基线文件路径
BASELINE_FILE = Path(__file__).parent.parent / "_cache" / "perception_baseline.json"

# 默认已知端口（CFA系统使用的端口）
KNOWN_PORTS = {5555, 5556, 5557, 5558, 8899}

# 基线偏移阈值
DRIFT_THRESHOLDS = {
    "cpu_percent": 30.0,      # CPU偏移超过30%
    "mem_percent": 20.0,      # 内存偏移超过20%
    "process_count": 50,      # 进程数偏移超过50
    "disk_usage_percent": 15.0  # 磁盘使用率偏移超过15%
}


class PerceptionLayer:
    """身体感知层（psutil驱动）"""
    
    def __init__(self):
        if not PSUTIL_AVAILABLE:
            raise RuntimeError("psutil not available")
        
        self.baseline: Optional[dict] = None
        self._load_baseline()
        
        # 加载运行时防护规则
        self._runtime_rules = {}
        self._config_friendly = set()
        self._threat_ports = {4444, 5555, 6666, 6667, 6668, 6669, 1234, 2345, 3456,
                             4567, 8081, 8082, 8443, 9001, 9002, 10000, 10001,
                             31337, 31338, 54321}
        self._load_runtime_rules()
        
        # 如果没有基线，自动生成
        if not self.baseline:
            self.generate_baseline()
        
        logger.info("PerceptionLayer initialized")
    
    def _load_runtime_rules(self):
        """从 self_awareness.json 加载运行时防护规则、威胁端口和友军名单"""
        try:
            path = Path(__file__).resolve().parent.parent / "config" / "self_awareness.json"
            if path.exists():
                config = json.loads(path.read_text(encoding="utf-8"))
                rules = config.get("runtime_protection", {})
                for name, rule in rules.items():
                    proc = rule.get("process", "").lower()
                    if proc:
                        self._runtime_rules[proc] = rule
                if self._runtime_rules:
                    logger.info(f"Runtime rules loaded: {len(self._runtime_rules)} rules")
                # 加载威胁端口
                ports = config.get("threat_ports", [])
                if ports:
                    self._threat_ports = set(ports)
                    logger.info(f"Threat ports loaded: {len(self._threat_ports)} ports")
                # 加载友军名单（self_awareness.json 中的 friendly_processes + whitelist_processes）
                self._config_friendly = set()
                for fp in config.get("friendly_processes", []):
                    name = fp.get("name", "").lower()
                    if name:
                        self._config_friendly.add(name)
                for wp in config.get("constitution_v1", {}).get("article_2_environment_tolerance", {}).get("whitelist_processes", []):
                    self._config_friendly.add(wp.lower())
                if self._config_friendly:
                    logger.info(f"Config friendly processes loaded: {len(self._config_friendly)} entries")
        except Exception as e:
            logger.warning(f"Failed to load runtime rules: {e}")
    
    def _load_baseline(self):
        """加载基线"""
        try:
            if BASELINE_FILE.exists():
                with open(BASELINE_FILE, 'r', encoding='utf-8') as f:
                    self.baseline = json.load(f)
                logger.info(f"Baseline loaded ({len(self.baseline.get('known_ports', []))} known ports)")
        except Exception as e:
            logger.warning(f"Failed to load baseline: {e}")
            self.baseline = None
    
    def _save_baseline(self):
        """保存基线"""
        try:
            BASELINE_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(BASELINE_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.baseline, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"Failed to save baseline: {e}")


    
    def check_system_health(self) -> Dict[str, Any]:
        """系统健康快照"""
        try:
            cpu = psutil.cpu_percent(interval=None)  # 非阻塞，返回上次测量值
            mem = psutil.virtual_memory()
            # P5.5: 跨平台磁盘路径
            if sys.platform == 'win32':
                disk_path = os.path.splitdrive(os.getcwd())[0] + os.sep
            else:
                disk_path = '/'
            disk = psutil.disk_usage(disk_path)
            
            return {
                "cpu_percent": cpu,
                "mem_percent": mem.percent,
                "mem_available_mb": round(mem.available / (1024 * 1024)),
                "disk_usage_percent": disk.percent,
                "disk_free_gb": round(disk.free / (1024 * 1024 * 1024), 1),
                "process_count": len(psutil.pids()),
                "boot_time": psutil.boot_time(),
                "timestamp": time.time()
            }
        except Exception as e:
            logger.error(f"Health check error: {e}")
            return {"error": str(e), "timestamp": time.time()}
    
    def detect_anomalous_processes(self) -> List[dict]:
        """检测异常进程（对比基线）"""
        anomalies = []
        baseline_procs = set()
        if self.baseline:
            baseline_procs = set(self.baseline.get("known_processes", []))
        
        try:
            # 先快速扫描所有进程（不含 cmdline，避免慢速系统调用）
            fast_procs = {}
            for proc in psutil.process_iter(['name', 'pid', 'cpu_percent', 'status']):
                try:
                    info = proc.info
                    name = info.get('name', '')
                    fast_procs[name.lower()] = info
                    # 检测高CPU进程
                    if info.get('cpu_percent', 0) > 80:
                        if name.lower() in ('system idle process', 'idle'):
                            continue
                        anomalies.append({
                            "type": "high_cpu", "name": name,
                            "pid": info['pid'], "cpu_percent": info['cpu_percent']
                        })
                    # 检测僵尸进程
                    if info.get('status') == 'zombie':
                        anomalies.append({
                            "type": "zombie", "name": name, "pid": info['pid']
                        })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            
            # 二次扫描：仅对运行时规则关注的进程获取 cmdline
            for rule_name in self._runtime_rules:
                proc_info = fast_procs.get(rule_name)
                if proc_info:
                    try:
                        p = psutil.Process(proc_info['pid'])
                        cmdline = p.cmdline() or []
                        cmd_text = ' '.join(cmdline).lower()
                        rule = self._runtime_rules[rule_name]
                        for pattern in rule.get("blocked_patterns", []):
                            if pattern.lower() in cmd_text:
                                anomalies.append({
                                    "type": "runtime_blocked",
                                    "name": rule_name,
                                    "pid": proc_info['pid'],
                                    "pattern": pattern,
                                    "cmdline": cmd_text[:200]
                                })
                                break
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
        except Exception as e:
            logger.error(f"Process scan error: {e}")
        
        return anomalies
    
    def detect_anomalous_ports(self) -> List[dict]:
        """检测未知监听端口和网络威胁"""
        anomalies = []
        known = set(KNOWN_PORTS)
        if self.baseline:
            known = known | set(self.baseline.get("known_ports", []))
        
        # 获取CFA Agent自身PID（排除）
        cfa_pid = os.getpid()
        cfa_parent_pid = os.getppid()
        
        # 友军白名单（硬编码 + 自动学习 + 配置文件，统一小写比较）
        from auto_whitelist import AutoWhitelist
        friendly_processes_lower = {
            'wxwork.exe', 'qoder.exe', 'opencode.exe',
            'python.exe', 'cfa_agent.py', 'gate_daemon.py', '_gui_server.py',
        }
        friendly_processes_lower.update(AutoWhitelist.get_learned())
        friendly_processes_lower.update(self._config_friendly)
        
        try:
            for conn in psutil.net_connections(kind='inet'):
                if conn.status == 'LISTEN':
                    port = conn.laddr.port
                    if port not in known:
                        pid = conn.pid
                        
                        # 排除CFA Agent自身
                        if pid == cfa_pid or pid == cfa_parent_pid:
                            continue
                        
                        proc_name = ""
                        if pid:
                            try:
                                proc = psutil.Process(pid)
                                proc_name = proc.name()
                                
                                # P5.7: 自我认知过滤（应用豁免规则）
                                from _self_awareness import get_self_awareness
                                sa = get_self_awareness()
                                if not sa.should_alert(proc_name, pid, port, "port_scan"):
                                    continue  # 豁免，不告警
                                
                                # 排除友军（含自动学习，小写不敏感）
                                if proc_name.lower() in friendly_processes_lower:
                                    continue
                                
                                # 自动学习：记录陌生进程，达标后自动加入白名单
                                ctx = {"ppid": proc.ppid() if hasattr(proc, 'ppid') else 0,
                                       "exe": proc.exe() if hasattr(proc, 'exe') else ""}
                                AutoWhitelist().observe(proc_name, ctx)
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                proc_name = "unknown"
                        
                        if port in self._threat_ports:
                            anomalies.append({
                                "type": "threat_port",
                                "port": port,
                                "pid": pid,
                                "process": proc_name,
                                "threat": f"威胁端口: {port}"
                            })
                        
                        anomalies.append({
                            "port": port,
                            "pid": pid,
                            "process": proc_name,
                            "address": conn.laddr.ip
                        })
        except Exception as e:
            logger.error(f"Port scan error: {e}")
        
        return anomalies
    
    def generate_baseline(self) -> dict:
        """生成资源消耗指纹（基线）"""
        health = self.check_system_health()
        
        # 收集当前监听端口
        ports = set()
        try:
            for conn in psutil.net_connections(kind='inet'):
                if conn.status == 'LISTEN':
                    ports.add(conn.laddr.port)
        except Exception:
            pass
        
        # 收集当前进程名（去重）
        proc_names = set()
        try:
            for proc in psutil.process_iter(['name']):
                try:
                    name = proc.info.get('name', '')
                    if name:
                        proc_names.add(name)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            pass
        
        self.baseline = {
            "generated_at": time.time(),
            "generated_at_str": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "cpu_percent": health.get("cpu_percent", 0),
            "mem_percent": health.get("mem_percent", 0),
            "process_count": health.get("process_count", 0),
            "disk_usage_percent": health.get("disk_usage_percent", 0),
            "known_ports": sorted(ports),
            "known_processes": sorted(proc_names)
        }
        
        self._save_baseline()
        logger.info(f"Baseline generated: {len(ports)} ports, {len(proc_names)} processes")
        return self.baseline
    
    def detect_baseline_drift(self, config: Dict = None) -> List[dict]:
        """检测基线偏移
        
        Args:
            config: 自我认知配置（可选），用于读取process_count_baseline
        """
        if not self.baseline:
            return []
        
        drifts = []
        current = self.check_system_health()
        
        # CPU偏移
        cpu_drift = abs(current.get("cpu_percent", 0) - self.baseline.get("cpu_percent", 0))
        if cpu_drift > DRIFT_THRESHOLDS["cpu_percent"]:
            drifts.append({
                "metric": "cpu_percent",
                "baseline": self.baseline["cpu_percent"],
                "current": current.get("cpu_percent", 0),
                "drift": round(cpu_drift, 1),
                "threshold": DRIFT_THRESHOLDS["cpu_percent"]
            })
        
        # 内存偏移
        mem_drift = abs(current.get("mem_percent", 0) - self.baseline.get("mem_percent", 0))
        if mem_drift > DRIFT_THRESHOLDS["mem_percent"]:
            drifts.append({
                "metric": "mem_percent",
                "baseline": self.baseline["mem_percent"],
                "current": current.get("mem_percent", 0),
                "drift": round(mem_drift, 1),
                "threshold": DRIFT_THRESHOLDS["mem_percent"]
            })
        
        # 进程数偏移（使用JSON配置的容忍区间）
        current_proc_count = current.get("process_count", 0)
        baseline_proc_count = self.baseline.get("process_count", 0)
        
        # 优先使用JSON配置的容忍区间
        tolerance_lower = DRIFT_THRESHOLDS.get("process_count", 50)  # 默认50
        tolerance_upper = DRIFT_THRESHOLDS.get("process_count", 50)
        
        if config:
            proc_config = config.get('environment_baseline', {}).get('process_count_baseline', {})
            tolerance_lower = proc_config.get('tolerance_lower', 200)
            tolerance_upper = proc_config.get('tolerance_upper', 450)
            
            # 新逻辑：检查当前进程数是否在容忍区间内
            if tolerance_lower <= current_proc_count <= tolerance_upper:
                # 在容忍区间内，不告警
                return drifts
        
        # 排除CFA Agent自身导致的进程数变化
        cfa_pid = os.getpid()
        cfa_children = []
        try:
            parent = psutil.Process(cfa_pid)
            cfa_children = [p.pid for p in parent.children(recursive=True)]
            cfa_children.append(cfa_pid)
        except:
            pass
        
        # 计算排除CFA后的进程数
        adjusted_count = current_proc_count - len(cfa_children)
        
        # 如果使用了JSON配置，检查调整后的进程数
        if config:
            if tolerance_lower <= adjusted_count <= tolerance_upper:
                return drifts
        else:
            # 旧逻辑：使用固定阈值
            adjusted_drift = abs(adjusted_count - baseline_proc_count)
            if adjusted_drift > DRIFT_THRESHOLDS["process_count"]:
                drifts.append({
                    "metric": "process_count",
                    "baseline": baseline_proc_count,
                    "current": current_proc_count,
                    "drift": adjusted_drift,
                    "threshold": DRIFT_THRESHOLDS["process_count"],
                    "note": f"已排除CFA Agent自身({len(cfa_children)}个进程)"
                })
        
        return drifts


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    p = PerceptionLayer()
    
    print("=== 系统健康 ===")
    health = p.check_system_health()
    for k, v in health.items():
        print(f"  {k}: {v}")
    
    print("\n=== 基线 ===")
    bl = p.baseline or p.generate_baseline()
    print(f"  已知端口: {bl.get('known_ports', [])}")
    print(f"  进程数: {bl.get('process_count', 0)}")
    
    print("\n=== 异常进程 ===")
    for a in p.detect_anomalous_processes():
        print(f"  {a}")
    
    print("\n=== 异常端口 ===")
    for a in p.detect_anomalous_ports():
        print(f"  port={a['port']} pid={a['pid']} proc={a['process']}")
    
    print("\n=== 基线偏移 ===")
    for d in p.detect_baseline_drift():
        print(f"  {d['metric']}: drift={d['drift']} (threshold={d['threshold']})")
    
    print("\n感知层测试完成!")
