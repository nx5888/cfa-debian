# OCR视觉验证体系——从Playwright文本提取到Umi-OCR真实验证

> **归档时间**: 2026-06-07
> **重要性**: high
> **标签**: OCR, Umi-OCR, RapidOCR-json, Playwright, 视觉回归, 数据验证
> **摘要**: 建立CFA盘古控制台的OCR自动化验证体系——Playwright截图→RapidOCR-json文字识别→关键词匹配→数据完整性判定

---

## 一、为什么需要OCR？

### 问题
Playwright的 `element.text_content()` 方法能读取DOM文本，但无法验证：
1. CSS渲染后的实际视觉效果（文字是否被截断/重叠/隐藏）
2. 数据是否真实从API填充到DOM（而非JS未执行完的占位符 `--`）
3. 用户实际看到的屏幕内容

### 方案演进
```
v1: Playwright text_content() → 误判（DOM有值但未渲染 = 虚假通过）
v2: 增加数据等待+text_is_not_placeholder → 部分准确（仍有漏判）
v3: Playwright截图 + Umi-OCR识别 → 真实验证用户看到的像素
```

---

## 二、OCR引擎选型

### Umi-OCR (RapidOCR-json.exe)
- 位置: `_memory_/skills/Umi-OCR-dev/`
- 引擎: `RapidOCR-json.exe` (ONNX推理，无需GPU)
- 模型: ch_PP-OCRv3_det + ch_PP-OCRv4_rec
- 调用: `python ocr_screen.py <image_path>`
- 特点: Windows原生exe，中文识别准确率高

### 使用方式
```python
sys.path.insert(0, r"D:/workspace/_memory_/skills/Umi-OCR-dev")
from ocr_screen import ocr_image

text = ocr_image("screenshot.png")
# 返回所有识别到的文字，每行一段
```

---

## 三、验证流水线

```python
# 1. Playwright 截图
page.locator(selector).click()
time.sleep(5)  # 等待API数据填充
page.screenshot(path=img_path)

# 2. OCR 识别
ocr_text = ocr_image(img_path)

# 3. 关键词匹配验证
keywords = ["在线", "运行中", "告警", "弹窗拦截"]
for kw in keywords:
    if kw in ocr_text:
        print(f"✅ {kw} 在OCR文本中")
    else:
        print(f"❌ {kw} 缺失")

# 4. 写入审计
write_verification("OCR闭环-{tab_name}", "feature_check", all_found, detail)
```

---

## 四、验证结果示例

### 性能监控TAB OCR输出
```
CPU频率    1098 / 1498 MHz
下载       45 KB/s
上传       26 KB/s
磁盘       181.7 / 386.8 GB
健康趋势
100        健康分
25%        热缓存加载率
full       运行模式
导出基线画像
```

### 关键指标
- 6/6 TAB OCR验证通过
- 关键词覆盖率：10/10（硬件监控+健康趋势）
- 识别语言：中英文混合

---

## 五、与Playwright文本提取的对比

| 方法 | 优点 | 缺点 |
|------|------|------|
| `text_content()` | 快速、无需OCR引擎 | 读不到渲染后截断/隐藏的文本，JS未完成时的占位符被误判为数据 |
| OCR截图识别 | 真实反映用户所见 | 需要OCR引擎，识别速度慢2-3秒，中文字号太小可能漏检 |

---

## 六、最佳实践

1. **等待策略**：5秒基础等待 + 轮询占位符消失（`--`/`加载中...`）
2. **关键词设计**：选TAB特有词汇（弹窗拦截/文件隔离/编码完整性），避免通用词（刷新/保存）
3. **引擎位置**：`_memory_/skills/Umi-OCR-dev/` 已锁定，勿重复安装其他OCR
4. **截图路径**：`_cache/visual_tests/ocr/` 自动保存，便于人工复查
