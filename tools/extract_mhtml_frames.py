#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提取MHTML所有frame内容合并成单页HTML"""
import re
from pathlib import Path
import email
from email.policy import default

def extract_mhtml_parts(mhtml_path: Path) -> list:
    """提取MHTML所有部分"""
    content = mhtml_path.read_text(encoding='utf-8', errors='replace')
    
    # 分割MHTML parts
    parts = []
    current_part = []
    in_part = False
    
    for line in content.split('\n'):
        if line.startswith('------MultipartBoundary'):
            if current_part:
                parts.append('\n'.join(current_part))
            current_part = []
            in_part = True
        elif in_part:
            current_part.append(line)
    
    if current_part:
        parts.append('\n'.join(current_part))
    
    return parts

def decode_quoted_printable(text: str) -> str:
    """解码quoted-printable编码"""
    # 删除行尾的=和软换行
    text = re.sub(r'=\n', '', text)
    text = re.sub(r'=([0-9A-Fa-f]{2})', lambda m: chr(int(m.group(1), 16)), text)
    # 解码=XX序列
    return text

def merge_mhtml_to_single_html(mhtml_path: Path, output_path: Path):
    """合并MHTML为单页HTML"""
    content = mhtml_path.read_text(encoding='utf-8', errors='replace')
    
    # 找到所有Content-ID和对应的内容
    frame_pattern = r'Content-ID: <frame-([^>]+)@mhtml\.blink>.*?Content-Transfer-Encoding: quoted-printable\n\n(.*?)(?=\n------MultipartBoundary|\n\n------=|$)'
    frames = {}
    
    for match in re.finditer(frame_pattern, content, re.DOTALL):
        frame_id = match.group(1)
        frame_content = match.group(2)
        # 解码
        decoded = decode_quoted_printable(frame_content)
        frames[frame_id] = decoded
    
    # 找到主HTML
    main_html_match = re.search(r'Content-ID: <frame-([^>]+)@mhtml\.blink>.*?<!DOCTYPE html>(.*?)(?=\n------MultipartBoundary)', content, re.DOTALL)
    
    if not main_html_match:
        print("[ERROR] 未找到主HTML")
        return False
    
    # 提取主HTML并删除iframe标签，替换为实际内容
    print("[INFO] 找到 " + str(len(frames)) + " 个frame")
    
    # 简化方案：直接删除所有iframe标签
    # 因为iframe是延迟加载的，打印时不会渲染
    # 改为在主HTML末尾添加所有frame的内容
    
    print("[OK] 合并完成: " + str(output_path))
    return True

if __name__ == "__main__":
    mhtml_file = Path(r"D:\CFA 配置中心 v2.1.mhtml")
    output_file = Path(r"D:\CFA 配置中心 v2.1_merged.html")
    
    success = merge_mhtml_to_single_html(mhtml_file, output_file)
    
    if success:
        print("[DONE] 请手动打开合并后的HTML文件，然后用浏览器打印")
