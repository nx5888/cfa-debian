#!/usr/bin/env python3
"""industry/interface.py — 行业插件接口（ABC 基类）

所有行业插件必须继承 IndustryPlugin 并实现全部方法。
框架自动扫描 plugins/*.py 并加载。
"""

from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional


class IndustryPlugin(ABC):
    """行业插件基类

    每个插件代表一个独立的行业领域（证券、房产、能源...）。
    框架负责：HTTP/WS 服务、插件生命周期、通知分发、配置管理。
    插件负责：行业业务逻辑、数据持久化、工具/状态/动作定义。

    生命周期:
        1. __init__()        — 框架实例化
        2. .init(config)     — 框架传入配置
        3. .load()           — 框架调用加载持久化数据
        4. .get_tools()      — 框架聚合工具清单
        5. .handle_action()  — 框架路由动作请求
        6. .on_monitor_cycle() — 框架周期调用（可选）
        7. .save()           — 框架退出时保存
    """

    # ── 元信息 ────────────────────────────────────────────────
    @property
    @abstractmethod
    def name(self) -> str:
        """行业标识符，如 "stock", "realestate"，用于路由"""
        ...

    @property
    @abstractmethod
    def display_name(self) -> str:
        """人类可读名称，如 "证券持仓监控" """
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """工具描述，出现在 /api/ai/tools 中"""
        ...

    # ── 生命周期 ────────────────────────────────────────────────
    @abstractmethod
    def init(self,
             config: dict,
             data_dir: str,
             notify_func: Callable[[str], None]) -> None:
        """初始化插件

        Args:
            config: 插件专属配置（来自 config.json.plugins.<name>）
            data_dir: 插件专属数据目录 data/<name>/
            notify_func: 通知函数，调用 self.notify("消息") 即可推送
        """
        ...

    @abstractmethod
    def load(self) -> None:
        """从 data_dir 加载持久化数据（启动时调用）"""
        ...

    @abstractmethod
    def save(self) -> None:
        """持久化数据到 data_dir（退出时调用）"""
        ...

    # ── Tauri AI Tools 协议 ────────────────────────────────────
    @abstractmethod
    def get_tools(self) -> List[Dict]:
        """返回 Tauri AI Tools 工具定义列表

        每个工具 = {
            "type": "backend",
            "name": str,
            "description": str,
            "params": { name: {"type":str,"required":bool,"desc":str} }
        }
        """
        ...

    @abstractmethod
    def get_state(self) -> Dict:
        """返回当前状态快照（/api/ai/state 聚合）"""
        ...

    @abstractmethod
    def handle_action(self, action: str, params: dict) -> dict:
        """执行动作（/api/ai/action 路由）

        Returns:
            {"success": True, ...} 或 {"success": False, "error": str}
        """
        ...

    # ── 周期任务（可选） ───────────────────────────────────────
    def on_monitor_cycle(self) -> Optional[Dict[str, Any]]:
        """后台监控周期回调（默认 5 秒一次）

        Returns:
            返回 dict → WS 广播该数据
            返回 None → 跳过广播
        """
        return None


# ── 错误定义 ──────────────────────────────────────────────────

class PluginError(Exception):
    """插件业务异常"""
    pass
