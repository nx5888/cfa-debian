"""CFA First 本地判断逻辑

功能：遇到问题先查本地向量库，能答就本地回答，不调 API。

算法：
1. 用户提问 → 转成查询向量
2. 调用 _qvec.py 取 Top-5 结果
3. 计算动态阈值（根据历史命中率调整，0.3-0.7）
4. 最高分 ≥ 动态阈值 → 本地回答
5. 最高分 < 动态阈值 → 回退 API
"""
import sys, os, json, argparse

# ═══ CFA 依赖自举 ═══
_deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_deps):
    exec(open(_deps, encoding='utf-8').read())
else:
    _deps2 = os.path.join(os.path.dirname(__file__), '..', '..', 'deps_tools', '_bootstrap.py')
    if os.path.exists(_deps2):
        exec(open(_deps2, encoding='utf-8').read())
# ════════════════════════════════════════════════════════════════════

from pathlib import Path
import time

PYTHON_PATH = Path(__file__).resolve().parent.parent / "deps_tools" / "python" / "python.exe"
QVEC_SCRIPT = Path(__file__).resolve() / "_qvec.py"
STATE_FILE = Path(__file__).resolve().parent.parent / "_cache" / "cfa_first_state.json"

BASE_THRESHOLD = 0.5
HIT_RATE_TARGET = 0.7


def load_state() -> dict:
    """加载历史状态"""
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding='utf-8'))
        except:
            pass
    return {"history": [], "hit_rate": 0.7}


def save_state(state: dict):
    """保存状态"""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')


def calculate_dynamic_threshold(history: list) -> float:
    """计算动态阈值：根据历史命中率调整"""
    if len(history) < 10:
        return BASE_THRESHOLD

    # 计算近 N 次的命中率
    recent = history[-20:]  # 看最近 20 次
    hit_count = sum(1 for x in recent if x == 1)
    hit_rate = hit_count / len(recent)

    # 动态调整：命中率高于目标则降低阈值（更自信），低于目标则提高阈值（更保守）
    adjustment = (hit_rate - HIT_RATE_TARGET) * 0.2
    threshold = BASE_THRESHOLD - adjustment

    # Clamp 到 [0.3, 0.7]
    return max(0.3, min(0.7, threshold))


COMPLEX_KEYWORDS = ["bug", "修复", "debug", "重构", "排查", "修改", "报错", "问题", "错误", "崩溃", "失败"]

def is_complex_task(query: str) -> bool:
    """检测复杂任务关键词，自动切换到完整模式"""
    q_lower = query.lower()
    return any(kw in q_lower for kw in COMPLEX_KEYWORDS)

def query_local(query: str) -> list:
    """调用本地向量检索"""
    try:
        import _qvec
        # 复杂任务使用完整模式（--full），否则使用紧凑模式
        compact = not is_complex_task(query)
        results = _qvec.vector_search(query, n_results=5, compact=compact)
        return results
    except Exception as e:
        print(f"检索失败: {e}", file=sys.stderr)
        return []


def format_answer(results: list) -> str:
    """格式化本地答案"""
    if not results:
        return ""
    lines = []
    for r in results[:3]:  # 只取前 3 条
        score = r.get("score", 0)
        title = r.get("title", "")
        # full 模式用 content_full，compact 模式用 content_snippet
        content = r.get("content_full") or r.get("content_snippet", "")
        lines.append(f"[{score:.2f}] {title}:\n{content[:300]}...")
    return "\n".join(lines)


def cfa_first(query: str, use_api_fallback: bool = True) -> dict:
    """CFA First 主函数

    返回：
    {
        "local_answer": str,  # 本地答案（空表示回退）
        "fallback": bool,     # 是否回退到 API
        "threshold": float,   # 使用的阈值
        "max_score": float,   # 最高分
        "results": list       # 检索结果
    }
    """
    state = load_state()
    history = state.get("history", [])

    # 计算动态阈值
    threshold = calculate_dynamic_threshold(history)

    # 本地检索
    results = query_local(query)
    max_score = results[0]["score"] if results else 0

    # 判断
    if max_score >= threshold:
        # 本地回答
        local_answer = format_answer(results)
        return {
            "local_answer": local_answer,
            "fallback": False,
            "threshold": threshold,
            "max_score": max_score,
            "results": results
        }
    else:
        # 回退到 API
        return {
            "local_answer": "",
            "fallback": True,
            "threshold": threshold,
            "max_score": max_score,
            "results": results
        }


def update_history(was_successful: bool):
    """更新历史记录"""
    state = load_state()
    history = state.get("history", [])
    history.append(1 if was_successful else 0)
    # 只保留最近 50 次
    history = history[-50:]
    state["history"] = history
    save_state(state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CFA First 本地判断")
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--update", type=int, help="更新历史：1=成功，0=失败")
    parser.add_argument("--debug", action="store_true", help="显示调试信息")
    args = parser.parse_args()

    if args.update is not None:
        update_history(args.update == 1)
        print(f"历史已更新: {'成功' if args.update == 1 else '失败'}")
        sys.exit(0)

    if not args.query:
        parser.print_help()
        sys.exit(1)

    result = cfa_first(args.query)

    print(f"阈值: {result['threshold']:.2f} | 最高分: {result['max_score']:.2f} | 回退: {result['fallback']}")
    print("-" * 40)
    if result["local_answer"]:
        print("【本地回答】")
        print(result["local_answer"])
    else:
        print("【需回退到 API】")