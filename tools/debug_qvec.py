"""调试 cfa_first"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

_deps = Path(__file__).parent.parent / "deps_tools" / "_bootstrap.py"
if _deps.exists():
    exec(open(_deps, encoding='utf-8').read())

import _qvec
import json

results = _qvec.vector_search("memory", n_results=5)
print(json.dumps(results, ensure_ascii=False, indent=2))