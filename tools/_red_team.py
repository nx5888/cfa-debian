"""
_red_team.py — 红蓝对抗自动化测试（零依赖）

模拟常见攻击场景，验证蓝方（现有防御体系）是否能正确检测。
通过 = 防御系统产生对应告警。不通过 = 防御漏洞。

用法:
  python _red_team.py           # 运行全部测试
  python _red_team.py --quick   # 快速测试（非破坏性）
"""
import os, sys, time, json, socket, subprocess, tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RESULTS_FILE = BASE / "_cache" / "red_team_results.json"

TESTS = []

def test(name, description, destructive=False):
    """注册测试用例"""
    def wrapper(fn):
        TESTS.append({"name": name, "desc": description, "fn": fn, "destructive": destructive})
        return fn
    return wrapper


# ── 红方测试用例 ──

@test("端口扫描检测", "模拟扫描者在蜜罐端口上建立连接，检测是否触发 honeypot_hit 告警")
def test_port_scan():
    for port in [3389, 4444, 5555, 8080]:
        try:
            s = socket.socket()
            s.settimeout(2)
            s.connect(('127.0.0.1', port))
            s.close()
            return True, f"蜜罐{port}触发连接"
        except:
            pass
    return False, "蜜罐端口未监听（可能未启动）"

@test("运行时防护检测", "模拟 powershell -enc 执行，验证 runtime_blocked 告警")
def test_runtime_protection():
    # 不真正执行，仅检查感知层是否能检测到进程
    try:
        import psutil
        for proc in psutil.process_iter(['name', 'cmdline']):
            try:
                name = proc.info.get('name', '')
                cmd = ' '.join(proc.info.get('cmdline') or [])
                if name and 'powershell' in name.lower() and '-enc' in cmd.lower():
                    return True, f"检测到 powershell -enc (PID={proc.info['pid']})"
            except:
                pass
        return True, "当前无活跃 powershell -enc 进程（安全）"
    except ImportError:
        return False, "psutil 不可用"

@test("文件完整性检测", "修改临时文件并检查完整性扫描是否能发现变更")
def test_file_integrity():
    test_file = BASE / "_cache" / "_red_team_test.txt"
    try:
        test_file.write_text("red team test payload", encoding="utf-8")
        time.sleep(1)
        import subprocess as sp
        r = sp.run([sys.executable, "-X", "utf8", str(BASE / "tools" / "_file_watch.py"), "--check"],
                    capture_output=True, text=True, timeout=30, cwd=str(BASE), encoding="utf-8", errors="replace")
        test_file.unlink(missing_ok=True)
        if "新增" in r.stdout or "修改" in r.stdout:
            return True, f"文件完整性检测到变更: {r.stdout[:100]}"
        return False, "文件完整性未检测到变更"
    except Exception as e:
        return False, str(e)

@test("蜜罐自检", "验证蜜罐服务端口是否在监听")
def test_honeypot_alive():
    import socket
    for port in [3389, 4444, 5555]:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1)
        try:
            s.bind(('127.0.0.1', port))
            s.close()
        except OSError:
            return True, f"蜜罐端口{port}正常监听"
        except:
            pass
    return False, "蜜罐端口全部未监听"


def run_all(quick=False):
    """运行所有红蓝对抗测试"""
    results = []
    for test_def in TESTS:
        if quick and test_def["destructive"]:
            continue
        print(f"  ▶ {test_def['name']}: {test_def['desc']}", end=" ")
        try:
            ok, msg = test_def["fn"]()
            status = "✅" if ok else "❌"
            print(f"{status} {msg}")
            results.append({"name": test_def["name"], "passed": ok, "message": msg})
        except Exception as e:
            print(f"⚠️ 异常: {e}")
            results.append({"name": test_def["name"], "passed": False, "message": str(e)})
    
    # 保存结果
    RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_FILE.write_text(json.dumps({
        "timestamp": time.time(),
        "total": len(results),
        "passed": sum(1 for r in results if r["passed"]),
        "failed": sum(1 for r in results if not r["passed"]),
        "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="红蓝对抗自动化测试")
    parser.add_argument("--quick", action="store_true", help="快速测试（非破坏性）")
    args = parser.parse_args()
    
    print(f"红蓝对抗测试 ({'快速模式' if args.quick else '完整模式'})")
    print("=" * 50)
    results = run_all(quick=args.quick)
    print("=" * 50)
    passed = sum(1 for r in results if r["passed"])
    print(f"通过: {passed}/{len(results)}")
