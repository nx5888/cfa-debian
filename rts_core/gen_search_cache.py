"""生成 search_cache.json — 匹配 data_server.py 的格式"""
import json, os, time, socket

OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "search_cache.json")

try:
    from pypinyin import lazy_pinyin, Style
    _HAS_PY = True
except:
    _HAS_PY = False
    def lazy_pinyin(t, style=None): return []

def _py_initials(name):
    if not _HAS_PY:
        return ""
    try:
        return ''.join(lazy_pinyin(name, style=Style.FIRST_LETTER)).upper()
    except:
        return ""

# data_server.py 已知的 TDX 服务器列表
SERVERS = [
    ('106.120.74.86', 7711),
    ('113.105.73.88', 7709),
    ('113.105.73.88', 7711),
    ('114.80.80.222', 7711),
    ('117.184.140.156', 7711),
    ('119.147.171.206', 443),
    ('119.147.171.206', 80),
    ('218.108.50.178', 7711),
    ('221.194.181.176', 7711),
    ('106.120.74.86', 7709),
]

def _test_host(ip, port, timeout=3):
    """快速检测服务器是否可达"""
    try:
        s = socket.create_connection((ip, port), timeout=timeout)
        s.close()
        return True
    except:
        return False

def generate():
    # 先找到可达的服务器
    server = None
    print("[PY] 探测通达信服务器...")
    for ip, port in SERVERS:
        if _test_host(ip, port):
            server = (ip, port)
            print(f"  [OK] {ip}:{port} 可达")
            break
        print(f"  [NO] {ip}:{port} 不通")

    if not server:
        print("[WARN] 所有 TDX 服务器都不通")
        print("方案：已创建空的 search_cache.json 占位文件，启动后端后会自动填充")
        with open(OUTPUT, "w", encoding="utf-8") as f:
            json.dump({"cache": [], "time": 0}, f)
        return False

    from pytdx.hq import TdxHq_API
    api = TdxHq_API()
    print(f"[CONN] 连接 {server[0]}:{server[1]}...")
    if not api.connect(*server):
        print("[ERR] 连接失败")
        return False

    cache = []
    seen = set()
    print("[IN] 拉取沪深全量代码表...")
    for market, prefix in [(0, "sz"), (1, "sh")]:
        page = 0
        while True:
            try:
                stocks = api.get_security_list(market, page * 1000)
            except:
                break
            if not stocks:
                break
            for s in stocks:
                code = str(s.get("code", "")).strip()
                name = str(s.get("name", "")).strip()
                if code and name and name not in ("", "N/A", "停牌"):
                    sym = f"{prefix}{code}"
                    if sym in seen:
                        continue
                    seen.add(sym)
                    piny = _py_initials(name)
                    cache.append([sym, name, market, piny])
            page += 1
            print(f"  {prefix} -> {len([c for c in cache if c[0].startswith(prefix)])} 条")

    api.disconnect()

    payload = {"cache": cache, "time": time.time()}
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    kb = os.path.getsize(OUTPUT) / 1024
    print(f"[OK] 已生成: {OUTPUT} ({len(cache)} 条, {kb:.1f}KB)")
    return True

if __name__ == "__main__":
    generate()
