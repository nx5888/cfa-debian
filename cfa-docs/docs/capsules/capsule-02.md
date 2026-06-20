# 认知胶囊 02：CFA 架构总览

> **源文件**: CFA实体Agent设计方案.md (1261L)
> **蒸馏时间**: 2026-06-01

---

## 一、系统层次

```
用户/GUI ←→ Agent (cfa_agent.py) ←→ 感知层 (_perception.py)
                              ↕
                   事件总线 (_event_bus.py)
                              ↕
                   信号管道 (_pipeline.py)
                              ↕
                   FCG 认知循环 (_fcg_gate.py)
```

## 二、核心进程

| 进程 | 端口 | 职责 |
|------|------|------|
| cfa_agent.py (盘古) | 5555/5556/5558 | 主循环，编排所有子系统 |
| _gui_server.py | 8899 | Web GUI（FastAPI + 静态文件） |
| gate_daemon.py | - | 闸门守护进程（文件完整性验证） |

## 三、60 秒主循环

```
活跃模式 (活动 < 5min): sleep=100ms, 广播=5s, 巡检=30s
空闲模式 (活动 > 5min): sleep=1s, 广播=30s, 巡检=60s
```

每轮执行：
1. 感知层采样 → 事件总线 → 信号管道
2. 状态 PUB 广播（ZMQ）
3. PerfMonitor 采样（CPU/内存/线程）
4. 子进程健康检查（5 秒间隔）
5. 元监控检查（300 秒间隔）
6. 告警汇总推送（60 秒间隔）

## 四、通信方式

- REQ/REP: `tcp://127.0.0.1:5555`（命令通道）
- PUB/SUB: `tcp://127.0.0.1:5556`（状态广播）
- PULL: `tcp://127.0.0.1:5558`（事件接收）
- HTTP: `tcp://0.0.0.0:8899`（GUI Web 服务）

## 五、启动顺序

1. Task Scheduler → `cfa_agent.py`
2. Agent 初始化：权限状态机 → ZMQ 绑定 → 子模块加载
3. `SubprocessManager.start_all()` → 启动 gate_daemon + 收养/启动 GUI
4. 进入主循环

## 六、数据流向

```
外部触发 → 感知层 → 事件总线 → 信号管道 → FCG 循环 → 知识归档
                                                ↓
                                           Firewall Gate → 执行动作
```
