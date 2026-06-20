"""
RapidOCR-json 截图文字识别工具 (Agent OCR 移植版)

功能：对图片进行 OCR 识别，输出纯文本。
适用：Windows / Linux / Docker，自动适配平台。

用法:
  python ocr_screen.py <图片路径>

示例:
  python ocr_screen.py screenshot.png
  python ocr_screen.py D:/images/test.jpg

输出: 识别到的文字内容（每行一段）

==================== Docker / Linux 部署说明 ====================
容器内执行以下命令安装依赖：

  # Debian/Ubuntu:
  apt-get update && apt-get install -y python3-pip
  pip install rapidocr-onnxruntime

  # Alpine:
  apk add py3-pip && pip install rapidocr-onnxruntime

  # 验证安装
  python -c "import rapidocr_onnxruntime; print('OK')"

安装完成后，ocr_screen.py 会在 Linux 下自动使用 rapidocr_onnxruntime。
Windows 下则自动使用 RapidOCR-json.exe（无需额外安装）。
================================================================
"""

import sys
import os
import platform
import json
import subprocess
import tempfile
import shutil
import re


def _has_chinese(path: str) -> bool:
    """检查路径是否包含中文字符"""
    return bool(re.search(r'[\u4e00-\u9fff]', path))


def _sanitize_path(image_path: str) -> str:
    """如果路径包含中文，复制到临时目录以确保兼容性"""
    image_path = os.path.abspath(image_path).replace("\\", "/")
    if not _has_chinese(image_path):
        return image_path
    # 复制到临时目录
    ext = os.path.splitext(image_path)[1]
    tmp_file = os.path.join(tempfile.gettempdir(), f"ocr_tmp_{os.getpid()}{ext}")
    try:
        shutil.copy2(image_path, tmp_file)
        return tmp_file.replace("\\", "/")
    except Exception as e:
        print(f"[Warning] 复制图片到临时路径失败: {e}", file=sys.stderr)
        return image_path


def _cleanup_temp(image_path: str) -> None:
    """清理临时文件"""
    if "ocr_tmp_" in image_path and os.path.exists(image_path):
        try:
            os.remove(image_path)
        except:
            pass

# ====== 路径配置 ======
ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
OCR_EXE = os.path.join(ENGINE_DIR, "RapidOCR-json.exe")

# 默认模型参数（Windows exe 用）
# 注意：必须指定 --models=models 指向模型目录
MODEL_ARGS = [
    "--models=models",
    "--det=ch_PP-OCRv4_det_infer.onnx",
    "--cls=ch_ppocr_mobile_v2.0_cls_infer.onnx",
    "--rec=rec_PP-OCRv5_server_infer.onnx",
    "--keys=ppocrv5_dict.txt",
]


def _ocr_windows(image_path: str) -> str:
    """Windows 下调用 RapidOCR-json.exe"""
    if not os.path.exists(OCR_EXE):
        return f"[Error] OCR引擎不存在: {OCR_EXE}"

    # 处理中文路径
    safe_path = _sanitize_path(image_path)

    model_str = " ".join(MODEL_ARGS)
    cmd_str = f'"{OCR_EXE}" {model_str} --image_path="{safe_path}"'

    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags = subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE

    try:
        result = subprocess.run(
            cmd_str,
            cwd=ENGINE_DIR,
            capture_output=True,
            timeout=60,
            startupinfo=startupinfo,
            shell=True,
            encoding='utf-8',
            errors='replace',
        )
    except subprocess.TimeoutExpired:
        return "[Error] OCR 超时"
    except Exception as e:
        return f"[Error] OCR 执行失败: {e}"
    finally:
        # 清理临时文件
        _cleanup_temp(safe_path)

    stdout = result.stdout.decode("utf-8", errors="replace")
    return _parse_json_result(stdout)


def _ocr_linux(image_path: str) -> str:
    """Linux/Docker 下调用 rapidocr_onnxruntime"""
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        return (
            "[Error] Linux 下需要安装 rapidocr_onnxruntime:\n"
            "  pip install rapidocr_onnxruntime\n\n"
            "或者使用 Docker 镜像时在 Dockerfile 中添加此依赖。"
        )

    engine = RapidOCR()
    result, elapse = engine(image_path)

    if not result:
        return "[OCR 未识别到文字]"

    texts = []
    for line in result:
        box, text, score = line
        if text and text.strip():
            texts.append(text.strip())
    return "\n".join(texts) if texts else "[OCR 未识别到文字]"


def _parse_json_result(output: str) -> str:
    """解析 RapidOCR-json.exe 的 JSON 输出"""
    texts = []
    for line in output.split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
            if data.get("code") == 100:
                for item in data.get("data", []):
                    text = item.get("text", "").strip()
                    if text:
                        texts.append(text)
        except json.JSONDecodeError:
            continue
    if texts:
        return "\n".join(texts)
    return output


def ocr_image(image_path: str) -> str:
    """对图片进行OCR识别，返回纯文本（自动适配平台）"""
    image_path = os.path.abspath(image_path).replace("\\", "/")
    if not os.path.exists(image_path):
        return f"[Error] 图片不存在: {image_path}"

    system = platform.system()
    if system == "Windows":
        return _ocr_windows(image_path)
    else:
        return _ocr_linux(image_path)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python ocr_screen.py <图片路径>")
        sys.exit(1)

    text = ocr_image(sys.argv[1])
    print(text)
