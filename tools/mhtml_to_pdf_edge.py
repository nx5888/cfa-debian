#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MHTML转PDF - 使用Edge浏览器"""
import sys
import subprocess
from pathlib import Path

def mhtml_to_pdf_edge(mhtml_path: str, pdf_path: str):
    """使用Edge浏览器转换MHTML到PDF"""
    mhtml_path = Path(mhtml_path)
    pdf_path = Path(pdf_path)
    
    if not mhtml_path.exists():
        print("[ERROR] 文件不存在: " + str(mhtml_path))
        return False
    
    print("[DOC] 转换: " + mhtml_path.name)
    print("[SIZE] 大小: " + str(round(mhtml_path.stat().st_size / 1024, 1)) + " KB")
    
    # Edge浏览器路径
    edge_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    
    if not Path(edge_path).exists():
        print("[ERROR] Edge浏览器不存在: " + edge_path)
        return False
    
    # 使用Edge打印到PDF
    # file:/// 协议打开本地文件
    file_url = "file:///" + str(mhtml_path).replace("\\", "/")
    
    cmd = [
        edge_path,
        "--headless",
        "--disable-gpu",
        "--print-to-pdf=" + str(pdf_path),
        "--print-to-pdf-no-header",
        "--virtual-time-budget=10000",  # 等待10秒让嵌套内容加载
        "--window-size=1920,10800",  # 超大窗口确保内容完整
        file_url
    ]
    
    print("[RUN] 启动Edge浏览器...")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30, encoding='utf-8', errors='replace')
    
    if result.returncode == 0 and pdf_path.exists():
        print("[OK] PDF已生成: " + str(pdf_path))
        print("[SIZE] PDF大小: " + str(round(pdf_path.stat().st_size / 1024, 1)) + " KB")
        return True
    else:
        print("[ERROR] 转换失败")
        if result.stderr:
            print("[STDERR] " + result.stderr[:500])
        return False

if __name__ == "__main__":
    mhtml_file = r"D:\CFA 配置中心 v2.1.mhtml"
    pdf_file = r"D:\CFA 配置中心 v2.1.pdf"
    
    success = mhtml_to_pdf_edge(mhtml_file, pdf_file)
    sys.exit(0 if success else 1)
