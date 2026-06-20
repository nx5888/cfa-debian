#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_gui_browser.py - CFA GUI浏览器自动化测试"""
import sys
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8899"

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        
        # 测试1: Dashboard
        print("\n=== 测试1: Dashboard ===")
        page.goto(BASE_URL, wait_until="networkidle")
        title = page.title()
        print(f"标题: {title}")
        
        # 检查是否有登录界面或主界面
        login_box = page.query_selector(".login-box")
        if login_box:
            print("发现登录界面")
            # 尝试登录（如果有默认密码）
        else:
            print("[OK] 直接进入主界面")
            
            # 检查侧边栏
            nav_items = page.query_selector_all(".nav-item")
            print(f"导航项数量: {len(nav_items)}")
            for item in nav_items:
                print(f"  - {item.inner_text()}")
        
        # 测试2: Memory Browser
        print("\n=== 测试2: Memory Browser ===")
        page.goto(f"{BASE_URL}/memory.html", wait_until="networkidle")
        
        search_box = page.query_selector("#searchInput")
        if search_box:
            print("[OK] 搜索框存在")
        else:
            print("[FAIL] 搜索框缺失")
        
        # 检查文件列表
        page.wait_for_timeout(1000)
        file_items = page.query_selector_all(".file-item")
        print(f"文件数量: {len(file_items)}")
        
        if len(file_items) > 0:
            # 点击第一个文件
            first = file_items[0]
            filename = first.inner_text()
            # 过滤emoji
            filename_clean = ''.join(c for c in filename if ord(c) < 65536)
            print(f"[点击文件] {filename_clean}")
            first.click()
            page.wait_for_timeout(1000)
            
            # 检查详情面板
            detail = page.query_selector("#detailPanel.show")
            if detail:
                print("[OK] 详情面板打开")
                detail_title = page.inner_text("#detailTitle")
                print(f"详情: {detail_title}")
            else:
                print("[FAIL] 详情面板未打开")
        
        # 测试3: Config Wizard
        print("\n=== 测试3: Config Wizard ===")
        page.goto(f"{BASE_URL}/config.html", wait_until="networkidle")
        
        tab_btns = page.query_selector_all(".tab-btn")
        print(f"配置TAB数量: {len(tab_btns)}")
        
        # 点击第一个TAB
        if len(tab_btns) > 0:
            first_tab = tab_btns[0]
            tab_name = first_tab.inner_text()
            print(f"[点击TAB] {tab_name}")
            first_tab.click()
            page.wait_for_timeout(1000)
            
            # 检查内容区域
            content = page.query_selector(".tab-pane.active")
            if content:
                print("[OK] TAB内容加载")
            else:
                print("[FAIL] TAB内容未加载")
        
        # 测试4: API响应内容
        print("\n=== 测试4: API响应 ===")
        page.goto(f"{BASE_URL}/api/memory/list", wait_until="networkidle")
        body = page.inner_text("body")
        data = eval(body) if body else {}
        print(f"/api/memory/list 返回: {len(data) if isinstance(data, list) else '非列表'}条")
        
        page.goto(f"{BASE_URL}/api/vector/stats", wait_until="networkidle")
        body = page.inner_text("body")
        print(f"/api/vector/stats 返回: {body[:100]}...")
        
        browser.close()
        print("\n[OK] 浏览器测试完成")

if __name__ == "__main__":
    main()
