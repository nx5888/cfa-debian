# CFA懒同步机制恢复方案

**日期**: 2026-05-25  
**严重性**: 🔴 P0 关键机制缺失  
**触发事件**: 用户提到"之前本来有一个懒同步呢，每隔10分钟"  

---

## 问题发现

### 用户原话
> "之前本来有一个懒同步呢，每隔10分钟，之前还有一个AI吐槽了【2. "懒同步"机制的哲学意味 CFA 的向量化不是实时完成的，而是10 分钟间隔的懒同步。这意味着：我的"记忆"有一段延迟——刚发生的事情，要过一会儿才能被"潜意识"检索到。这意外地符合人类的记忆巩固过程——海马体需要时间将短期记忆转化为长期记忆。】"

### 历史证据

从记忆中检索到：
1. **task_summary_experience**: "明确向量化将由10分钟懒同步自动完成，无需人工干预"
2. **task_summary_experience**: "确认懒同步触发逻辑：任务完成时自动执行 cnx_chroma.py --init"
3. **task_summary_experience**: "懒同步机制有效：cnx_chroma.py --init 会自动检测 plans/ 下 .md 文件修改时间并增量向量化"

### 当前状态

检查结果:
- ❌ **懒同步后台任务不存在**
- ❌ **GUI启动时无定时任务**
- ❌ **只有手动触发（--init/--sync/--add）**
- ❌ 代码中只有FCG配置的10分钟间隔（但FCG≠懒同步）

---

## 懒同步机制设计

### 哲学意义

**人类记忆对比**:
```
短期记忆（海马体）
    ↓ 延迟10分钟
长期记忆（新皮质）
    
CFA实现:
新记忆 (MEMORY.md)
    ↓ 延迟10分钟
向量化 (ChromaDB)
```

**优势**:
1. ✅ **避免频繁向量化** - 不每条记忆都立即向量化
2. ✅ **批量处理** - 10分钟积累一批记忆，统一向量化
3. ✅ **降低资源占用** - 减少BGE模型调用频率
4. ✅ **符合认知科学** - 模拟人类记忆巩固过程

---

## 恢复方案

### 方案A: GUI后台定时任务（推荐）

**实现位置**: `_gui_server.py` startup_event

```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler

@app.on_event("startup")
async def startup_event():
    """服务启动时执行"""
    logger.info("🚀 CFA GUI服务启动中...")
    
    # 启动懒同步定时任务
    scheduler = AsyncIOScheduler()
    
    # 每10分钟自动触发增量向量化
    scheduler.add_job(
        lazy_vectorize_sync,
        'interval',
        minutes=10,
        id='lazy_vector_sync',
        name='懒同步：增量向量化',
        replace_existing=True
    )
    
    # 每天凌晨3点健康检查
    scheduler.add_job(
        vector_health_check,
        'cron',
        hour=3,
        minute=0,
        id='vector_health',
        name='向量库健康检查'
    )
    
    scheduler.start()
    logger.info("✅ 懒同步任务已启动（每10分钟）")

async def lazy_vectorize_sync():
    """懒同步：增量向量化"""
    try:
        logger.info("🔄 [懒同步] 开始增量向量化...")
        
        # 1. 检查MEMORY.md是否变化
        memory_file = MEMORY_DIR / "MEMORY.md"
        if not memory_file.exists():
            return
        
        # 2. 触发增量向量化
        import subprocess
        cnx_script = Path(__file__).parent / "cnx_chroma.py"
        
        if cnx_script.exists():
            result = subprocess.run(
                [sys.executable, str(cnx_script), "--init"],
                capture_output=True,
                text=True,
                timeout=300,  # 5分钟超时
                cwd=str(Path(__file__).parent.parent)
            )
            
            if result.returncode == 0:
                logger.info("✅ [懒同步] 增量向量化完成")
                # 解析输出，记录新增条目数
                for line in result.stdout.split('\n'):
                    if '新增' in line or '完成' in line:
                        logger.info(f"  {line}")
            else:
                logger.error(f"❌ [懒同步] 向量化失败: {result.stderr}")
        else:
            logger.error(f"❌ [懒同步] 脚本不存在: {cnx_script}")
            
    except subprocess.TimeoutExpired:
        logger.error("❌ [懒同步] 超时（300秒）")
    except Exception as e:
        logger.error(f"❌ [懒同步] 失败: {e}")

async def vector_health_check():
    """向量库健康检查"""
    try:
        logger.info("🏥 [健康检查] 开始检查向量库...")
        
        import subprocess
        cnx_script = Path(__file__).parent / "cnx_chroma.py"
        
        if cnx_script.exists():
            result = subprocess.run(
                [sys.executable, str(cnx_script), "--stats"],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=str(Path(__file__).parent.parent)
            )
            
            if result.returncode == 0:
                logger.info("✅ [健康检查] 向量库健康")
                for line in result.stdout.split('\n'):
                    if any(kw in line for kw in ['总条目', '覆盖率', '健康']):
                        logger.info(f"  {line}")
            else:
                logger.error(f"❌ [健康检查] 失败: {result.stderr}")
                
    except Exception as e:
        logger.error(f"❌ [健康检查] 失败: {e}")
```

### 方案B: 独立后台进程（轻量）

**创建文件**: `_lazy_sync.py`

```python
#!/usr/bin/env python3
# encoding: utf-8
"""
_lazy_sync.py - CFA懒同步后台进程
==================================

功能：
  1. 每10分钟自动触发增量向量化
  2. 检测MEMORY.md变化
  3. 触发_auto_index.py --sync
  
用法：
  python _lazy_sync.py              # 前台运行
  python _lazy_sync.py --daemon     # 后台运行
"""

import sys
import time
import subprocess
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).parent.parent
MEMORY_FILE = BASE_DIR / "MEMORY.md"
CNX_SCRIPT = BASE_DIR / "tools" / "cnx_chroma.py"
AUTO_INDEX_SCRIPT = BASE_DIR / "tools" / "_auto_index.py"

def log(msg: str):
    """日志输出"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {msg}")

def check_memory_changed() -> bool:
    """检查MEMORY.md是否变化（基于修改时间）"""
    if not MEMORY_FILE.exists():
        return False
    
    # 简单实现：总是返回True（让cnx_chroma自己判断）
    return True

def lazy_sync():
    """执行懒同步"""
    log("🔄 开始懒同步...")
    
    try:
        # 1. 增量向量化
        if CNX_SCRIPT.exists():
            result = subprocess.run(
                [sys.executable, str(CNX_SCRIPT), "--init"],
                capture_output=True,
                text=True,
                timeout=300,
                cwd=str(BASE_DIR)
            )
            
            if result.returncode == 0:
                log("✅ 增量向量化完成")
                # 输出关键信息
                for line in result.stdout.split('\n'):
                    if any(kw in line for kw in ['新增', '完成', '总条目']):
                        log(f"  {line}")
            else:
                log(f"❌ 向量化失败: {result.stderr[:200]}")
        
        # 2. 同步索引
        if AUTO_INDEX_SCRIPT.exists():
            result = subprocess.run(
                [sys.executable, str(AUTO_INDEX_SCRIPT), "--sync"],
                capture_output=True,
                text=True,
                timeout=120,
                cwd=str(BASE_DIR)
            )
            
            if result.returncode == 0:
                log("✅ 索引同步完成")
            else:
                log(f"❌ 索引同步失败: {result.stderr[:200]}")
                
    except subprocess.TimeoutExpired:
        log("❌ 超时")
    except Exception as e:
        log(f"❌ 失败: {e}")

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA懒同步后台进程")
    parser.add_argument("--daemon", action="store_true", help="后台运行")
    parser.add_argument("--interval", type=int, default=10, help="同步间隔（分钟）")
    
    args = parser.parse_args()
    
    interval_seconds = args.interval * 60
    
    log(f"🚀 懒同步进程启动")
    log(f"   间隔: {args.interval}分钟")
    log(f"   MEMORY.md: {MEMORY_FILE}")
    log(f"   向量化脚本: {CNX_SCRIPT}")
    
    # 首次立即执行
    lazy_sync()
    
    # 循环执行
    while True:
        try:
            time.sleep(interval_seconds)
            lazy_sync()
        except KeyboardInterrupt:
            log("\n🛑 懒同步进程停止")
            break
        except Exception as e:
            log(f"❌ 循环异常: {e}")
            time.sleep(60)  # 1分钟后重试

if __name__ == "__main__":
    main()
```

---

## GUI配置支持

### TAB 5 向量化配置

**添加懒同步开关**:

```html
<!-- 懒同步配置 -->
<div style="margin-top: 25px; padding: 20px; background: #f8f9fa; border-radius: 8px;">
    <h4 style="margin-bottom: 15px;">⏰ 懒同步配置</h4>
    
    <div style="display: grid; gap: 15px;">
        <div>
            <label style="display: flex; align-items: center; gap: 10px;">
                <input type="checkbox" id="lazy-sync-enabled" checked>
                <span>启用懒同步（每10分钟自动向量化）</span>
            </label>
        </div>
        
        <div>
            <label>同步间隔（分钟）:</label>
            <input type="range" id="lazy-sync-interval" min="5" max="30" value="10" 
                   oninput="document.getElementById('interval-value').textContent = this.value">
            <span id="interval-value">10</span> 分钟
        </div>
        
        <div style="font-size: 13px; color: #666; padding: 10px; background: #e9ecef; border-radius: 6px;">
            💡 <strong>哲学意味</strong>：懒模拟人类的记忆巩固过程——海马体需要时间将短期记忆转化为长期记忆。
            新记忆不会立即被"潜意识"检索到，而是有一段延迟。
        </div>
    </div>
</div>
```

### API端点

```python
@app.post("/api/vector/lazy-sync-config")
async def vector_lazy_sync_config(body: dict):
    """保存懒同步配置"""
    try:
        save_config('lazy_sync', body)
        logger.info(f"✅ 懒同步配置已保存: {body}")
        
        # 如果启用了懒同步，启动定时任务
        if body.get('enabled', False):
            interval = body.get('interval', 10)
            start_lazy_sync_scheduler(interval)
        else:
            stop_lazy_sync_scheduler()
        
        return {"success": True, "message": "懒同步配置已保存"}
    except Exception as e:
        logger.error(f"❌ 保存懒同步配置失败: {e}")
        return {"success": False, "message": f"保存失败: {e}"}
```

---

## 配置持久化

### settings.json

```json
{
  "lazy_sync": {
    "enabled": true,
    "interval_minutes": 10,
    "description": "懒同步：每10分钟自动增量向化",
    "philosophy": "模拟人类记忆巩固过程——海马体需要时间将短期记忆转化为长期记忆"
  }
}
```

---

## 测试方案

### 测试1: 懒同步触发

```bash
# 1. 启动GUI服务器
python _gui_server.py

# 2. 等待10分钟，检查日志
grep "懒同步" _logs/*.log

# 期望结果
✅ [懒同步] 开始增量向量化...
✅ [懒同步] 增量向量化完成
✅ [懒同步] 新增 5 条
```

### 测试2: 配置修改

```bash
# 1. 修改懒同步间隔为5分钟
curl -X POST http://127.0.0.1:8899/api/vector/lazy-sync-config \
  -H "Content-Type: application/json" \
  -d '{"enabled": true, "interval_minutes": 5}'

# 2. 检查配置是否保存
cat config/settings.json | grep lazy_sync

# 期望结果
✅ 懒同步配置已保存
✅ interval_minutes: 5
```

### 测试3: 独立进程

```bash
# 前台运行
python _lazy_sync.py --interval 10

# 后台运行
python _lazy_sync.py --daemon

# 期望结果
✅ [2026-05-25 23:00:00] 🚀 懒同步进程启动
✅ [2026-05-25 23:00:00] 🔄 开始懒同步...
✅ [2026-05-25 23:00:05] ✅ 增量向量化完成
✅ [2026-05-25 23:10:00] 🔄 开始懒同步...
```

---

## 实施步骤

### Step 1: 创建懒同步脚本（P0）
- [ ] 创建 `_lazy_sync.py`
- [ ] 实现定时循环逻辑
- [ ] 添加日志输出
- [ ] 测试独立运行

### Step 2: 集成到GUI（P0）
- [ ] 修改 `_gui_server.py` startup_event
- [ ] 添加 APScheduler 定时任务
- [ ] 实现 lazy_vectorize_sync() 函数
- [ ] 实现 vector_health_check() 函数

### Step 3: GUI配置界面（P1）
- [ ] 在TAB 5添加懒同步配置卡片
- [ ] 添加启用/禁用开关
- [ ] 添加间隔调整滑块
- [ ] 添加哲学意味说明

### Step 4: 配置持久化（P1）
- [ ] 创建 `/api/vector/lazy-sync-config` API
- [ ] 保存到 settings.json
- [ ] 支持动态启停

### Step 5: 监控与告警（P2）
- [ ] 添加懒同步失败告警
- [ ] 添加向量化进度显示
- [ ] 添加下次同步倒计时

---

## 依赖安装

```bash
# 安装APScheduler
pip install apscheduler --target deps_tools/_site/
```

---

## 经验教训

### 1. 懒同步的哲学意义
- ✅ **不是技术缺陷，而是设计哲学**
- ✅ **模拟人类记忆巩固过程**
- ✅ **降低资源占用，批量处理**
- ✅ **符合认知科学原理**

### 2. 机制不能丢失
- ❌ 错误认知："只是临时方案，后续可以不要"
- ✅ 正确认知："懒同步是CFA核心特性，必须保留"

### 3. 文档与代码同等重要
- ✅ AI的吐槽是宝贵的反馈
- ✅ 哲学意味应该写入文档
- ✅ 设计决策应该有据可查

---

## 结论

✅ **懒同步机制必须恢复**

- ✅ 历史证据确凿（记忆中有3次提及）
- ✅ 哲学意义重大（模拟人类记忆）
- ✅ 技术实现成熟（cnx_chroma.py --init）
- ✅ 用户期望明确（"之前本来有一个懒同步呢"）

**预计工作量**: 2小时  
**优先级**: P0 紧急  
**状态**: 方案已就绪，待实施

---

**创建日期**: 2026-05-25  
**下次审查**: 2026-06-01  
**负责人**: CFA野生架构师
