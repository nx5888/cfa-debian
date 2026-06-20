# coding: utf-8
"""
通达信交易接口 - 对接实盘成交回报
=================================
方案：通过 TdxTradeServer REST API 获取成交回报

TdxTradeServer 是第三方开源项目，提供通达信交易接口的 REST API。
项目地址: https://github.com/rainx/TdxTradeServer

使用方法：
1. 安装 TdxTradeServer: python get_tdx_trader_server.py
2. 启动服务: TdxTradeServer.exe
3. 默认端口: 8090
4. 本模块对接其 API 获取成交回报
"""

import json
import time
import logging
from typing import List, Dict, Optional, Callable
from datetime import datetime
from threading import Thread, Event
import urllib.request
import urllib.error

# ── 日志配置 ────────────────────────────────────────────────────────
_logger = logging.getLogger("tdx_trade")

# ── TdxTradeServer 默认配置 ──────────────────────────────────────────
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8090


class TdxTradeClient:
    """
    通达信交易客户端 - 获取实盘成交回报
    
    功能：
    - 查询当日成交记录
    - 监听成交回报（轮询方式）
    - 计算交易盈亏
    - 触发 CircuitBreaker 熔断
    
    用法：
    client = TdxTradeClient(host="127.0.0.1", port=8090)
    client.connect("your_account", "your_password")
    
    # 注册亏损检测回调
    def on_trade_closed(profit: float):
        circuit_breaker.on_trade_closed(profit)
    
    client.register_callback(on_trade_closed)
    client.start_monitoring()
    """
    
    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT):
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.session = None
        self.logged_in = False
        self.account_id = ""
        
        # 成交记录缓存（用于检测新成交）
        self._known_trades: Dict[str, Dict] = {}  # {trade_id: trade_data}
        self._last_query_time = 0
        
        # 回调函数
        self._callbacks: List[Callable[[Dict], None]] = []
        
        # 轮询线程
        self._poll_thread: Optional[Thread] = None
        self._stop_event = Event()
    
    # ── API 请求基础方法 ─────────────────────────────────────────────
    
    def _request(self, method: str, endpoint: str, data: dict = None) -> Optional[dict]:
        """发送 HTTP 请求到 TdxTradeServer"""
        url = f"{self.base_url}{endpoint}"
        try:
            if method.upper() == "GET":
                req = urllib.request.Request(url)
            else:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(data).encode("utf-8") if data else None,
                    headers={"Content-Type": "application/json"}
                )
                req.get_method = lambda: method.upper()
            
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                if result.get("success"):
                    return result.get("data")
                else:
                    _logger.error(f"API 请求失败: {result.get('msg')}")
                    return None
        except urllib.error.URLError as e:
            _logger.warning(f"无法连接 TdxTradeServer: {e}")
            return None
        except Exception as e:
            _logger.error(f"API 请求异常: {e}")
            return None
    
    # ── 连接与认证 ───────────────────────────────────────────────────
    
    def connect(self, account: str, password: str, server: str = "1") -> bool:
        """
        连接交易服务器并登录
        
        参数:
            account: 资金账号
            password: 交易密码
            server: 站点编号（1=平安, 2=主机, 默认1）
        
        返回:
            bool: 登录是否成功
        """
        result = self._request("POST", "/api/login", {
            "account": account,
            "password": password,
            "server": server
        })
        
        if result:
            self.logged_in = True
            self.account_id = account
            self.session = result.get("session")
            _logger.info(f"成功登录交易服务器, 账号: {account}")
            return True
        
        _logger.error("登录交易服务器失败")
        return False
    
    def disconnect(self) -> bool:
        """登出交易服务器"""
        if not self.logged_in:
            return True
        
        result = self._request("POST", "/api/logout")
        self.logged_in = False
        self.session = None
        return result is not None
    
    # ── 成交回报查询 ─────────────────────────────────────────────────
    
    def get_today_trades(self) -> List[Dict]:
        """
        获取当日成交记录
        
        返回:
            List[Dict]: 成交记录列表，每条记录包含:
                - stock_code: 证券代码
                - stock_name: 证券名称
                - direction: 买卖方向 (买入/卖出)
                - trade_price: 成交价格
                - trade_amount: 成交数量
                - trade_time: 成交时间
                - trade_id: 成交编号
        """
        if not self.logged_in:
            _logger.warning("未登录交易服务器")
            return []
        
        result = self._request("GET", "/api/trades")
        if result and isinstance(result, list):
            return result
        return []
    
    def get_today_orders(self) -> List[Dict]:
        """
        获取当日委托记录
        
        返回:
            List[Dict]: 委托记录列表
        """
        if not self.logged_in:
            return []
        
        result = self._request("GET", "/api/orders")
        if result and isinstance(result, list):
            return result
        return []
    
    def get_positions(self) -> List[Dict]:
        """
        获取当前持仓
        
        返回:
            List[Dict]: 持仓列表
        """
        if not self.logged_in:
            return []
        
        result = self._request("GET", "/api/positions")
        if result and isinstance(result, list):
            return result
        return []
    
    def get_balance(self) -> Optional[Dict]:
        """获取账户资金余额"""
        if not self.logged_in:
            return None
        
        result = self._request("GET", "/api/balance")
        return result
    
    # ── 成交回报监听 ─────────────────────────────────────────────────
    
    def register_callback(self, callback: Callable[[Dict], None]) -> None:
        """
        注册成交回调函数
        
        参数:
            callback: 回调函数，签名: callback(trade_data: Dict)
                trade_data 包含:
                    - stock_code: 证券代码
                    - direction: 买卖方向
                    - trade_price: 成交价格
                    - trade_amount: 成交数量
                    - trade_time: 成交时间
                    - profit: 盈亏金额（仅平仓时有值）
        """
        self._callbacks.append(callback)
    
    def unregister_callback(self, callback: Callable[[Dict], None]) -> None:
        """取消注册回调函数"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def _notify_trade(self, trade: Dict) -> None:
        """通知所有回调有新成交"""
        for callback in self._callbacks:
            try:
                callback(trade)
            except Exception as e:
                _logger.error(f"回调执行异常: {e}")
    
    def _detect_new_trades(self) -> List[Dict]:
        """
        检测新增的成交记录
        
        通过对比历史缓存，发现新增成交
        """
        all_trades = self.get_today_trades()
        new_trades = []
        
        for trade in all_trades:
            trade_id = trade.get("trade_id", "")
            if trade_id and trade_id not in self._known_trades:
                # 新成交
                self._known_trades[trade_id] = trade
                new_trades.append(trade)
                _logger.info(f"新成交: {trade.get('stock_name')} {trade.get('direction')} "
                           f"{trade.get('trade_amount')}股 @{trade.get('trade_price')}")
        
        return new_trades
    
    def start_monitoring(self, interval: float = 5.0) -> None:
        """
        开始轮询监听成交回报
        
        参数:
            interval: 轮询间隔（秒），默认5秒
        """
        if self._poll_thread and self._poll_thread.is_alive():
            _logger.warning("已在监听中")
            return
        
        self._stop_event.clear()
        
        def poll_loop():
            _logger.info(f"开始监听成交回报 (间隔{interval}秒)")
            while not self._stop_event.is_set():
                try:
                    new_trades = self._detect_new_trades()
                    for trade in new_trades:
                        self._notify_trade(trade)
                except Exception as e:
                    _logger.error(f"监听异常: {e}")
                
                self._stop_event.wait(timeout=interval)
            
            _logger.info("停止监听成交回报")
        
        self._poll_thread = Thread(target=poll_loop, daemon=True)
        self._poll_thread.start()
    
    def stop_monitoring(self) -> None:
        """停止轮询监听"""
        self._stop_event.set()
        if self._poll_thread:
            self._poll_thread.join(timeout=3)
            self._poll_thread = None


# ── 平仓盈亏计算 ──────────────────────────────────────────────────────

class PositionTracker:
    """
    持仓追踪器 - 计算交易盈亏
    
    用法：
    tracker = PositionTracker()
    
    # 开仓
    tracker.open_position("600519", "buy", 1800.0, 100)
    
    # 平仓（根据成交回报）
    tracker.close_position("600519", "sell", 1820.0, 100)  # 盈利 2000元
    
    # 或自动匹配平仓
    def on_trade(trade):
        if trade['direction'] == '卖出':
            tracker.auto_close(trade['stock_code'], trade['trade_price'], trade['trade_amount'])
    """
    
    def __init__(self):
        # 持仓: {stock_code: [{direction, price, amount, time}]}
        self._positions: Dict[str, List[Dict]] = {}
        # 开仓成本记录
        self._cost_basis: Dict[str, float] = {}
    
    def open_position(self, stock_code: str, direction: str, price: float, amount: int) -> None:
        """记录开仓"""
        if stock_code not in self._positions:
            self._positions[stock_code] = []
        
        self._positions[stock_code].append({
            "direction": direction,
            "price": price,
            "amount": amount,
            "time": datetime.now().isoformat()
        })
        
        # 更新成本
        if stock_code not in self._cost_basis:
            self._cost_basis[stock_code] = 0.0
        
        if direction.lower() in ["buy", "买入"]:
            self._cost_basis[stock_code] += price * amount
        else:
            self._cost_basis[stock_code] -= price * amount  # 做空
    
    def close_position(self, stock_code: str, direction: str, 
                      price: float, amount: int) -> Optional[float]:
        """
        平仓并计算盈亏
        
        返回:
            float: 盈亏金额（正=盈利，负=亏损）
        """
        if stock_code not in self._positions or not self._positions[stock_code]:
            _logger.warning(f"无持仓记录: {stock_code}")
            return None
        
        # 简单匹配：假设 FIFO
        pos = self._positions[stock_code]
        if not pos:
            return None
        
        # 计算盈亏
        open_pos = pos[0]
        if direction.lower() in ["sell", "卖出"]:
            # 平多仓
            profit = (price - open_pos["price"]) * amount
        else:
            # 平空仓
            profit = (open_pos["price"] - price) * amount
        
        # 移除已平仓记录
        pos.pop(0)
        
        _logger.info(f"平仓 {stock_code}: 盈亏 {profit:.2f}元")
        return profit
    
    def auto_close(self, stock_code: str, price: float, amount: int) -> Optional[float]:
        """自动匹配平仓方向"""
        if stock_code not in self._positions or not self._positions[stock_code]:
            return None
        
        pos = self._positions[stock_code][0]
        direction = "sell" if pos["direction"].lower() in ["buy", "买入"] else "buy"
        
        return self.close_position(stock_code, direction, price, amount)
    
    def get_positions(self) -> Dict[str, List[Dict]]:
        """获取当前持仓"""
        return self._positions
    
    def get_cost_basis(self, stock_code: str) -> float:
        """获取持仓成本"""
        return self._cost_basis.get(stock_code, 0.0)


# ── 集成到风控系统 ───────────────────────────────────────────────────

class TradeRiskMonitor:
    """
    交易风控监控器 - 监听成交回报，驱动熔断器
    
    用法：
    monitor = TradeRiskMonitor(
        circuit_breaker=circuit_breaker,
        trade_client=trade_client
    )
    
    # 或者使用手动模式
    monitor = TradeRiskMonitor(circuit_breaker=circuit_breaker)
    
    # 手动记录盈亏
    monitor.record_trade(is_profit=True)   # 盈利
    monitor.record_trade(is_profit=False)  # 亏损
    """
    
    def __init__(self, circuit_breaker=None):
        self.circuit_breaker = circuit_breaker
        self.position_tracker = PositionTracker()
        self.trade_client: Optional[TdxTradeClient] = None
        self.consecutive_losses = 0
        self.total_trades = 0
        self.total_profits = 0
        self.total_losses = 0
    
    def bind_trade_client(self, client: TdxTradeClient) -> None:
        """绑定交易客户端"""
        self.trade_client = client
        
        # 注册成交回调
        def on_trade(trade: Dict):
            self._on_trade(trade)
        
        client.register_callback(on_trade)
    
    def _on_trade(self, trade: Dict) -> None:
        """处理成交回报"""
        stock_code = trade.get("stock_code", "")
        direction = trade.get("direction", "")
        price = trade.get("trade_price", 0)
        amount = trade.get("trade_amount", 0)
        
        _logger.info(f"收到成交回报: {stock_code} {direction} {amount}股 @{price}")
        
        if direction in ["买入", "buy", "Buy"]:
            # 开仓
            self.position_tracker.open_position(stock_code, direction, price, amount)
        
        elif direction in ["卖出", "sell", "Sell"]:
            # 平仓
            profit = self.position_tracker.auto_close(stock_code, price, amount)
            if profit is not None:
                self.record_trade(is_profit=profit > 0, profit=profit)
    
    def record_trade(self, is_profit: bool = None, profit: float = None) -> Dict:
        """
        记录交易结果，驱动熔断器
        
        参数:
            is_profit: 是否盈利
            profit: 盈亏金额（正=盈利，负=亏损）
        
        返回:
            Dict: 操作结果
        """
        self.total_trades += 1
        
        # 判断盈亏
        if is_profit is None:
            if profit is not None:
                is_profit = profit > 0
            else:
                is_profit = True  # 默认盈利
        
        if is_profit:
            self.total_profits += 1
            self.consecutive_losses = 0
            result = {"action": "reset", "consecutive_losses": 0}
        else:
            self.total_losses += 1
            self.consecutive_losses += 1
            result = {"action": "record_loss", "consecutive_losses": self.consecutive_losses}
        
        # 更新熔断器
        if self.circuit_breaker:
            breaker_result = self.circuit_breaker.on_trade_closed(
                profit if profit else (1 if is_profit else -1)
            )
            result["circuit_breaker"] = breaker_result
        
        _logger.info(f"记录交易: {'盈利' if is_profit else '亏损'}, "
                    f"连续亏损: {self.consecutive_losses}")
        
        return result
    
    def get_status(self) -> Dict:
        """获取风控状态"""
        return {
            "total_trades": self.total_trades,
            "total_profits": self.total_profits,
            "total_losses": self.total_losses,
            "consecutive_losses": self.consecutive_losses,
            "win_rate": self.total_profits / max(self.total_trades, 1),
            "is_frozen": self.circuit_breaker.is_frozen() if self.circuit_breaker else False,
        }


# ── 测试代码 ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    # 示例：手动模式测试
    print("=" * 60)
    print("通达信交易接口测试")
    print("=" * 60)
    
    # 创建风控监控器
    monitor = TradeRiskMonitor()
    
    # 模拟交易
    print("\n模拟交易测试:")
    print("-" * 40)
    
    # 交易1: 盈利
    result = monitor.record_trade(is_profit=True)
    print(f"交易1: 盈利 -> {result}")
    
    # 交易2: 亏损
    result = monitor.record_trade(is_profit=False)
    print(f"交易2: 亏损 -> {result}")
    
    # 交易3: 亏损
    result = monitor.record_trade(is_profit=False)
    print(f"交易3: 亏损 -> {result}")
    
    # 查看状态
    print("-" * 40)
    print(f"风控状态: {monitor.get_status()}")
    
    print("\n" + "=" * 60)
    print("如需对接实盘交易:")
    print("1. 安装 TdxTradeServer: python get_tdx_trader_server.py")
    print("2. 启动服务后，配置 host/port")
    print("3. 调用 client.connect(账号, 密码)")
    print("4. 调用 monitor.bind_trade_client(client)")
    print("=" * 60)