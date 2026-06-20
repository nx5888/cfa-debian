#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MHTML转PDF工具"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

def mhtml_to_pdf(mhtml_path: str, pdf_path: str):
    """MHTML转PDF"""
    mhtml_path = Path(mhtml_path)
    pdf_path = Path(pdf_path)
    
    if not mhtml_path.exists():
        print(f"❌ 文件不存在: {mhtml_path}")
        return False
    
    print(f"[DOC] 转换: {mhtml_path.name}")
    print(f"[SIZE] 大小: {mhtml_path.stat().st_size / 1024:.1f} KB")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        
        # 读取MHTML内容
        mhtml_content = mhtml_path.read_text(encoding='utf-8', errors='replace')
        
        # 设置viewport为A4宽度
        page.set_viewport_size({"width": 1280, "height": 800})
        
        # 加载MHTML内容
        page.set_content(mhtml_content, wait_until="networkidle")
        
        # 等待内容渲染
        page.wait_for_timeout(2000)
        
        # 导出PDF（A4尺寸）
        page.pdf(
            path=str(pdf_path),
            format="A4",
            print_background=True,
            margin={"top": "20mm", "bottom": "20mm", "left": "15mm", "right": "15mm"}
        )
        
        browser.close()
    
    print(f"[OK] PDF已生成: {pdf_path}")
    print(f"[SIZE] PDF大小: {pdf_path.stat().st_size / 1024:.1f} KB")
    return True

if __name__ == "__main__":
    mhtml_file = r"D:\CFA 配置中心 v2.1.mhtml"
    pdf_file = r"D:\CFA 配置中心 v2.1.pdf"
    
    success = mhtml_to_pdf(mhtml_file, pdf_file)
    sys.exit(0 if success else 1)
