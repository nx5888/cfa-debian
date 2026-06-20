#!/usr/bin/env python3
"""
集成验证：测试 ONNX 预缓存功能。

用法:
    python3 tools/tests/test_onnx_precache.py [--clear-cache]

场景覆盖:
    1. 模型已缓存 → 预热应秒级完成
    2. 模型未缓存 → 预热应下载并缓存（需网络，~40s）
    3. 断网场景  → 预热应 gracefully fail（log error 不阻塞）
"""

import os
import sys
import time
import shutil

# 将 tools/ 加入 path 以便导入 _gui_server
_TEST_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.dirname(_TEST_DIR)
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

ONNX_CACHE_DIR = os.path.join(
    os.path.expanduser("~"), ".cache", "chroma",
    "onnx_models", "all-MiniLM-L6-v2"
)
ONNX_ARCHIVE = os.path.join(ONNX_CACHE_DIR, "onnx.tar.gz")


def test_already_cached():
    """场景1：模型已缓存 → 预热应秒级完成"""
    print("\n🧪 场景1: 模型已缓存")
    if not os.path.isfile(ONNX_ARCHIVE):
        print("  ⏭️  跳过：模型未缓存")
        return True
    
    from _gui_server import _ensure_onnx_model_cached
    t0 = time.time()
    try:
        _ensure_onnx_model_cached()
        elapsed = time.time() - t0
        if elapsed < 10:
            print(f"  ✅ 预热完成 ({elapsed:.1f}s) — 缓存命中")
            return True
        else:
            print(f"  ⚠️  耗时异常 ({elapsed:.1f}s) — 可能未命中缓存")
            return False
    except Exception as e:
        print(f"  ❌ 预热异常: {e}")
        return False


def test_clear_and_recache():
    """场景2：清除缓存后重新预热"""
    print("\n🧪 场景2: 清除缓存 → 重新预热")
    if not os.path.isfile(ONNX_ARCHIVE):
        print("  ⏭️  跳过：模型从未缓存")
        return True
    
    # 备份缓存
    _backup = ONNX_ARCHIVE + ".bak"
    shutil.copy2(ONNX_ARCHIVE, _backup)
    
    # 清除缓存
    os.remove(ONNX_ARCHIVE)
    print("  📦 缓存已清除")
    
    from _gui_server import _ensure_onnx_model_cached
    t0 = time.time()
    try:
        _ensure_onnx_model_cached()
        elapsed = time.time() - t0
        if elapsed > 5:
            print(f"  ✅ 预热完成 ({elapsed:.1f}s) — 重新下载")
            result = True
        else:
            print(f"  ⚠️  耗时异常短 ({elapsed:.1f}s) — 可能未实际下载")
            result = False
    except Exception as e:
        print(f"  ❌ 预热异常: {e}")
        result = False
    
    # 恢复缓存
    shutil.move(_backup, ONNX_ARCHIVE)
    return result


def test_no_network():
    """场景3：模拟断网（ONNX 模型不存在 + 无法下载）"""
    import socket
    print("\n🧪 场景3: 模拟网络不可达")
    
    # 保存原始 archive（如果有）
    had_cache = os.path.isfile(ONNX_ARCHIVE)
    if had_cache:
        _backup = ONNX_ARCHIVE + ".bak.network"
        shutil.copy2(ONNX_ARCHIVE, _backup)
        os.remove(ONNX_ARCHIVE)
    
    # 保存原始 DNS 配置
    _orig_resolver = socket.getaddrinfo
    
    def _blocking_resolver(host, port, *args, **kwargs):
        raise socket.gaierror("模拟 DNS 解析失败")
    
    socket.getaddrinfo = _blocking_resolver
    
    from _gui_server import _ensure_onnx_model_cached
    t0 = time.time()
    try:
        _ensure_onnx_model_cached()
        elapsed = time.time() - t0
        # 应快速失败（< 30s）且不阻塞
        if elapsed < 30:
            print(f"  ✅ 断网场景优雅降级 ({elapsed:.1f}s)")
            result = True
        else:
            print(f"  ⚠️  耗时过长 ({elapsed:.1f}s)")
            result = False
    except Exception as e:
        print(f"  ❌ 预热异常: {e}")
        result = False
    finally:
        socket.getaddrinfo = _orig_resolver
        if had_cache:
            shutil.move(_backup, ONNX_ARCHIVE)
    
    return result


def test_py_compile():
    """验证 py_compile 语法正确性"""
    print("\n🧪 场景4: py_compile 语法验证")
    import py_compile
    try:
        py_compile.compile(os.path.join(_TOOLS_DIR, "_gui_server.py"), doraise=True)
        print("  ✅ _gui_server.py 语法正确")
    except py_compile.PyCompileError as e:
        print(f"  ❌ 语法错误: {e}")
        return False
    
    try:
        py_compile.compile(os.path.join(_TOOLS_DIR, "cfa_agent.py"), doraise=True)
        print("  ✅ cfa_agent.py 语法正确")
    except py_compile.PyCompileError as e:
        print(f"  ❌ 语法错误: {e}")
        return False
    
    return True


if __name__ == "__main__":
    print("=" * 60)
    print("🧪 CFA ONNX 预缓存集成验证")
    print("=" * 60)
    
    # 解析参数
    if "--clear-cache" in sys.argv:
        if os.path.isfile(ONNX_ARCHIVE):
            os.remove(ONNX_ARCHIVE)
            print("📦 缓存已清除")
    
    results = []
    
    # 场景4: 语法验证
    results.append(("py_compile", test_py_compile()))
    
    # 场景1: 已缓存
    results.append(("已缓存", test_already_cached()))
    
    # 场景3: 断网
    results.append(("断网降级", test_no_network()))
    
    # 场景2: 清除缓存
    if "--clear-cache" in sys.argv:
        results.append(("重新下载", test_clear_and_recache()))
    
    print("\n" + "=" * 60)
    print("📊 验证汇总")
    for name, passed in results:
        status = "✅" if passed else "❌"
        print(f"  {status} {name}")
    
    all_pass = all(r[1] for r in results)
    print(f"\n{'✅ 全部通过' if all_pass else '❌ 存在失败'}")
    sys.exit(0 if all_pass else 1)
