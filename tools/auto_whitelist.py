import json, time
from pathlib import Path
from collections import defaultdict

_MEMORY_DIR = Path(__file__).resolve().parent.parent
_CACHE_DIR = _MEMORY_DIR / "_cache"
_OBSERVED_FILE = _CACHE_DIR / "observed_entities.json"
_VIOLATIONS_FILE = _CACHE_DIR / "gate_violations.json"

_PROMOTE_THRESHOLD = 5
_RECENCY_WINDOW = 600


class AutoWhitelist:
    """自动白名单学习器：观察→统计→转正，零延迟零依赖"""

    def __init__(self):
        self._load()

    def _load(self):
        try:
            if _OBSERVED_FILE.exists():
                self._data = json.loads(_OBSERVED_FILE.read_text(encoding="utf-8"))
            else:
                self._data = {"observed": {}, "promoted": []}
        except Exception:
            self._data = {"observed": {}, "promoted": []}

    def _save(self):
        try:
            _CACHE_DIR.mkdir(parents=True, exist_ok=True)
            _OBSERVED_FILE.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def observe(self, proc_name: str, ctx: dict = None) -> None:
        key = proc_name.lower().strip()
        if not key:
            return
        promoted = set(self._data.get("promoted", []))
        if key in promoted:
            return
        if ctx:
            if not self._parent_safe(ctx):
                return
            if not self._path_safe(ctx):
                return
            if self._has_violation(key):
                return
        sighting = self._data.setdefault("observed", {}).get(key, 0)
        self._data["observed"][key] = sighting + 1
        self._data.setdefault("last_seen", {})[key] = time.time()
        if self.should_promote(key):
            self._promote(key)
        self._save()

    def should_promote(self, key: str) -> bool:
        count = self._data.get("observed", {}).get(key, 0)
        last = self._data.get("last_seen", {}).get(key, 0)
        return count >= _PROMOTE_THRESHOLD and (time.time() - last) < _RECENCY_WINDOW

    def remove(self, key: str):
        """从白名单中移除指定进程"""
        key = key.lower().strip()
        promoted = set(self._data.get("promoted", []))
        promoted.discard(key)
        self._data["promoted"] = sorted(promoted)
        self._data.get("observed", {}).pop(key, None)
        self._data.get("last_seen", {}).pop(key, None)
        self._save()

    def _promote(self, key: str):
        promoted = set(self._data.get("promoted", []))
        promoted.add(key)
        self._data["promoted"] = sorted(promoted)
        self._data["observed"].pop(key, None)
        self._data.get("last_seen", {}).pop(key, None)
        self._save()
        self._sync_to_vector(key)

    def _sync_to_vector(self, key: str):
        try:
            from cnx_chroma import add_entry
            add_entry(
                title=key,
                content=f"Auto-learned whitelist entry: {key}",
                priority="normal",
                tags=["whitelist", "auto_learned"],
                source="auto_learned",
            )
        except Exception:
            pass

    @staticmethod
    def get_learned() -> set:
        try:
            if _OBSERVED_FILE.exists():
                data = json.loads(_OBSERVED_FILE.read_text(encoding="utf-8"))
                return set(data.get("promoted", []))
        except Exception:
            pass
        return set()

    @staticmethod
    def get_report() -> dict:
        try:
            if _OBSERVED_FILE.exists():
                return json.loads(_OBSERVED_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {"observed": {}, "promoted": []}

    def _parent_safe(self, ctx: dict) -> bool:
        ppid = ctx.get("ppid", 0)
        if ppid <= 1:
            return False
        return True

    def _path_safe(self, ctx: dict) -> bool:
        exe = ctx.get("exe", "") or ""
        if not exe:
            return True
        unsafe = [r"\Windows\System32\cscript.exe", r"\Windows\System32\wscript.exe",
                  r"\Windows\System32\cmd.exe", r"\Windows\System32\powershell.exe"]
        for u in unsafe:
            if u.lower() in exe.lower():
                return False
        return True

    def _has_violation(self, key: str) -> bool:
        try:
            if _VIOLATIONS_FILE.exists():
                data = json.loads(_VIOLATIONS_FILE.read_text(encoding="utf-8"))
                for v in data:
                    vname = (v.get("action") or v.get("type") or "").lower()
                    if vname and (key in vname or vname in key):
                        return True
        except Exception:
            pass
        return False


MONITOR = AutoWhitelist()
