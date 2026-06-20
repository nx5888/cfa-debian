# Python设计模式应用于CFA
> **来源**: 四人帮(GoF)、Python Cookbook、CFA代码库分析
> **分类**: software_eng
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要

设计模式是常见软件设计问题的可复用解决方案。在CFA中，设计模式分为三类——创建型、结构型和行为型——每类在代理架构中服务于不同的目的。本文档将每种模式映射到具体的CFA代码。

## 内容

### 1. 创建型模式

#### 单例模式——运行时模式管理器

单例模式确保一个类只有一个实例。CFA在`_runtime_mode.py`中使用此模式，运行时模式（AUTONOMOUS vs MANDATORY_GATE）必须在全局保持一致。

```python
class RuntimeMode:
    _instance = None
    _mode = "AUTONOMOUS"

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def set_mode(self, mode: str):
        self._mode = mode

    def get_mode(self) -> str:
        return self._mode
```

**CFA位置**: `_runtime_mode.py` — 手动锁和模式检测使用此模式防止状态冲突。

#### 工厂模式——蜜罐端口工厂

工厂模式将对象创建委托给子类。在`_honeypot.py`中，每个蜜罐端口（2222、3333、4444、5555）由一个工厂创建，该工厂为每个端口配置协议处理器。

```python
class HoneypotFactory:
    @staticmethod
    def create(port: int) -> HoneypotServer:
        if port == 2222:
            return SSHHoneypot(port)
        elif port == 3333:
            return HTTPHoneypot(port)
        elif port in (4444, 5555):
            return GenericHoneypot(port)
        raise ValueError(f"Unsupported port: {port}")
```

这样可以在不修改服务器启动逻辑的情况下添加新的蜜罐类型。

### 2. 结构型模式

#### 仓储模式——知识库访问

仓储模式将数据访问抽象在类似集合的接口后面。CFA的`knowledge_base/`通过一个处理知识文档读写和索引的仓储层进行访问。

```python
class KnowledgeRepository:
    def __init__(self, base_path: str):
        self.base_path = base_path

    def get_by_category(self, category: str) -> list[dict]:
        """返回分类文件夹中的所有文档。"""
        path = os.path.join(self.base_path, "knowledge", category)
        return [self._load(f) for f in os.listdir(path) if f.endswith(".md")]

    def save(self, document: dict) -> bool:
        """持久化文档并验证。"""
        ...
```

应用于`_hot_cache_loader.py`和`_evalog.py`的知识文档访问。

#### 观察者模式——事件总线（ZeroMQ PUB/SUB）

观察者模式定义了一对多的依赖关系。CFA的ZeroMQ事件总线（5556端口PUB，5558端口PULL）是一个分布式观察者：主循环发布事件，订阅者响应。

```python
# 发布者（cfa_agent.py 主循环）
context = zmq.Context()
publisher = context.socket(zmq.PUB)
publisher.bind("tcp://*:5556")
publisher.send_json({"event": "file_change", "path": "/some/path"})

# 订阅者（其他位置）
subscriber = context.socket(zmq.SUB)
subscriber.connect("tcp://localhost:5556")
subscriber.setsockopt_string(zmq.SUBSCRIBE, "")
message = subscriber.recv_json()
```

这解耦了事件生产者（文件监视器、感知模块）和消费者（延迟同步、热缓存加载器）。

### 3. 行为型模式

#### 策略模式——风暴策略引擎

策略模式定义了一系列算法并使它们可以互换。`_storm_policy.py`实现了三种策略：

```python
class StormStrategy(ABC):
    @abstractmethod
    def should_drop(self, cpu: float, mem: float) -> bool: ...

class AutoStrategy(StormStrategy):
    def should_drop(self, cpu: float, mem: float) -> bool:
        return cpu > 85.0 or mem > 90.0

class ExemptStrategy(StormStrategy):
    def should_drop(self, cpu: float, mem: float) -> bool:
        return False

class DropWithSummaryStrategy(StormStrategy):
    def should_drop(self, cpu: float, mem: float) -> bool:
        return True
```

策略根据CPU/内存阈值在运行时切换策略。

#### 模板方法模式——故障隔离管道

模板方法模式定义算法的骨架，让子类重写步骤。`_fault_isolation.py`将其用于隔离管道：

```python
class FaultIsolator:
    def isolate(self, fault: Fault) -> IsolationResult:
        self._detect(fault)
        self._contain(fault)
        self._remediate(fault)
        self._report(fault)

    def _detect(self, fault): ...
    def _contain(self, fault): ...
    def _remediate(self, fault): ...
    def _report(self, fault): ...
```

子类可以针对不同故障类型重写`_remediate`而无需更改管道。

### 模式分类参考

| 分类 | 目的 | CFA示例 |
|----------|---------|-------------|
| 创建型 | 对象创建机制 | 单例（`_runtime_mode`）、工厂（`_honeypot`） |
| 结构型 | 对象组合 | 仓储（知识库）、观察者（事件总线） |
| 行为型 | 对象通信 | 策略（`_storm_policy`）、模板方法（`_fault_isolation`） |

## 对CFA的适用性

CFA中的设计模式并非学术概念——它们解决实际问题：全局状态一致性（单例）、动态服务创建（工厂）、解耦事件处理（观察者）、运行时算法切换（策略）和一致故障处理（模板方法）。每种模式映射到`_memory_/tools/`中的特定CFA模块。

## 参考

- Gamma, E. 等. "设计模式：可复用面向对象软件的基础" (GoF)
- CFA源码：`_runtime_mode.py`、`_honeypot.py`、`_storm_policy.py`、`_fault_isolation.py`、`_hot_cache_loader.py`
- Python 3.10+ ABC文档：https://docs.python.org/3/library/abc.html
