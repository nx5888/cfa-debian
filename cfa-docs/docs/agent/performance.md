# 📈 性能监控

## 功能说明

详细性能监控和健康趋势分析。

## 核心功能

### 1. 详细性能报告
- CPU使用率（当前/均值/峰值）
- 内存占用（当前/均值/峰值）
- 线程数（当前/峰值）
- 采样点数量
- 采样窗口大小

### 2. 健康趋势
- **健康分**: 综合评分（0-100）
- **缓存命中率**: 向量库缓存效率
- **运行模式**: Full/Degraded/LocalOnly/Locked
- 趋势覆盖：连续3次health_score<60或cache_hit_rate<5%触发降级

## API接口

```
GET /api/performance       # 获取详细性能数据
GET /api/health/trend      # 获取健康趋势
```

## 数据模型

```json
{
  "current": {"cpu_percent": 15.2, "mem_mb": 245.8, "threads": 12},
  "average": {"cpu_percent": 18.5, "mem_mb": 250.3},
  "peak": {"cpu_percent": 45.0, "mem_mb": 380.2},
  "sample_count": 60,
  "window_size": 60
}
```

## 对应源码

- **前端**: `dist/gui/agent.html` (L395-409, L720-740)
- **后端**: `tools/_gui_server.py` (/api/performance)
- **核心逻辑**: `tools/_runtime_mode.py` (RuntimeMonitor类)
