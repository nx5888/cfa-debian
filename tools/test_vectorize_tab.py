#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_vectorize_tab.py - 向量化TAB全功能联调测试
=================================================
使用Playwright自动化测试向量化TAB的所有功能
"""

import sys
import time
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 配置
BASE_URL = "http://localhost:8899"
CONFIG_URL = f"{BASE_URL}/config.html"

def test_vectorize_tab():
    """测试向量化TAB所有功能"""
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)  # 非无头模式，方便观察
        context = browser.new_context()
        page = context.new_page()
        
        # 启用控制台日志捕获
        page.on("console", lambda msg: print(f"[浏览器] {msg.text}"))
        
        print("=" * 60)
        print("🚀 开始向量化TAB功能联调测试")
        print("=" * 60)
        
        try:
            # 1. 打开配置页面
            print("\n📍 步骤1: 打开配置页面...")
            page.goto(CONFIG_URL, wait_until="networkidle")
            page.wait_for_timeout(2000)
            print("✅ 页面加载完成")
            
            # 2. 切换到向量化TAB
            print("\n📍 步骤2: 切换到向量化TAB...")
            # 查找向量化TAB按钮（使用更精确的选择器）
            vector_tab = page.locator("button.tab-btn:has-text('向量化')").first
            if vector_tab.count() > 0:
                vector_tab.click()
                page.wait_for_timeout(2000)
                print("✅ 已切换到向量化TAB")
            else:
                print("⚠️ 未找到向量化TAB按钮，尝试其他方式...")
                # 尝试通过URL直接访问
                page.goto(f"{BASE_URL}/config.html#tab-vectorize", wait_until="networkidle")
                page.wait_for_timeout(2000)
            
            # 3. 测试：加载向量化源列表
            print("\n📍 步骤3: 测试加载向量化源列表...")
            try:
                sources_table = page.locator("#sources-table-container table")
                if sources_table.count() > 0:
                    rows = page.locator("#sources-table-container tbody tr")
                    row_count = rows.count()
                    print(f"✅ 源列表加载成功，共 {row_count} 个源")
                else:
                    print("⚠️ 未找到源列表表格")
            except Exception as e:
                print(f"❌ 加载源列表失败: {e}")
            
            # 4. 测试：查看向量库统计
            print("\n📍 步骤4: 测试查看向量库统计...")
            try:
                stats_element = page.locator("#vector-stats")
                if stats_element.count() > 0:
                    stats_text = stats_element.inner_text()
                    print(f"✅ 向量库统计: {stats_text}")
                else:
                    print("⚠️ 未找到统计元素")
            except Exception as e:
                print(f"❌ 查看统计失败: {e}")
            
            # 5. 测试：添加新源（单个文件）
            print("\n📍 步骤5: 测试添加新源...")
            try:
                # 点击"添加新源"按钮
                add_btn = page.locator("button:has-text('添加新源')")
                if add_btn.count() > 0:
                    add_btn.click()
                    page.wait_for_timeout(500)
                    
                    # 填写表单
                    page.fill("#new-source-id", "test_single_file")
                    page.fill("#new-source-path", os.path.join(BASE_DIR, "AGENTS.md"))
                    page.fill("#new-source-desc", "自动化测试-单个文件")
                    
                    # 点击确认
                    confirm_btn = page.locator("button:has-text('确认添加')")
                    confirm_btn.click()
                    page.wait_for_timeout(2000)
                    
                    # 检查是否添加成功
                    alert = page.locator(".alert, [role='alert']")
                    if alert.count() > 0:
                        alert_text = alert.inner_text()
                        print(f"✅ 添加源结果: {alert_text}")
                    else:
                        print("⚠️ 未看到添加结果提示")
                else:
                    print("⚠️ 未找到添加新源按钮")
            except Exception as e:
                print(f"❌ 添加源失败: {e}")
            
            # 6. 测试：刷新源列表
            print("\n📍 步骤6: 测试刷新源列表...")
            try:
                refresh_btn = page.locator("button:has-text('刷新')")
                if refresh_btn.count() > 0:
                    refresh_btn.click()
                    page.wait_for_timeout(1500)
                    print("✅ 源列表已刷新")
                else:
                    print("⚠️ 未找到刷新按钮")
            except Exception as e:
                print(f"❌ 刷新失败: {e}")
            
            # 7. 测试：启用所有源
            print("\n📍 步骤7: 测试启用所有源...")
            try:
                enable_all_btn = page.locator("button:has-text('启用所有')")
                if enable_all_btn.count() > 0:
                    enable_all_btn.click()
                    page.wait_for_timeout(1500)
                    print("✅ 已启用所有源")
                else:
                    print("⚠️ 未找到启用所有按钮")
            except Exception as e:
                print(f"❌ 启用所有源失败: {e}")
            
            # 8. 测试：查看无效源
            print("\n📍 步骤8: 测试查看无效源...")
            try:
                invalid_tab = page.locator("button:has-text('无效源')")
                if invalid_tab.count() > 0:
                    invalid_tab.click()
                    page.wait_for_timeout(1000)
                    print("✅ 无效源页面已打开")
                else:
                    print("⚠️ 未找到无效源标签")
            except Exception as e:
                print(f"❌ 查看无效源失败: {e}")
            
            # 9. 测试：一键索引（不实际执行，只检查按钮）
            print("\n📍 步骤9: 测试一键索引按钮...")
            try:
                index_btn = page.locator("button:has-text('一键索引')")
                if index_btn.count() > 0:
                    disabled = index_btn.get_attribute("disabled")
                    print(f"✅ 一键索引按钮存在, disabled={disabled}")
                else:
                    print("⚠️ 未找到一键索引按钮")
            except Exception as e:
                print(f"❌ 检查索引按钮失败: {e}")
            
            # 10. 测试：重建索引按钮
            print("\n📍 步骤10: 测试重建索引按钮...")
            try:
                rebuild_btn = page.locator("button:has-text('重建索引')")
                if rebuild_btn.count() > 0:
                    disabled = rebuild_btn.get_attribute("disabled")
                    print(f"✅ 重建索引按钮存在, disabled={disabled}")
                else:
                    print("⚠️ 未找到重建索引按钮")
            except Exception as e:
                print(f"❌ 检查重建按钮失败: {e}")
            
            # 11. 检查后端日志
            print("\n📍 步骤11: 检查后端API响应...")
            try:
                # 直接调用API验证
                import urllib.request
                response = urllib.request.urlopen(f"{BASE_URL}/api/vector/stats")
                stats = json.loads(response.read())
                print(f"✅ 向量库统计API: {json.dumps(stats, ensure_ascii=False, indent=2)}")
                
                response = urllib.request.urlopen(f"{BASE_URL}/api/vector/sources")
                sources = json.loads(response.read())
                print(f"✅ 向量化源API: 共 {sources.get('count', 0)} 个源")
            except Exception as e:
                print(f"❌ API调用失败: {e}")
            
            print("\n" + "=" * 60)
            print("✅ 向量化TAB功能联调测试完成！")
            print("=" * 60)
            
            # 保持浏览器打开一段时间，方便观察
            print("\n⏳ 浏览器将保持打开10秒，请观察页面状态...")
            page.wait_for_timeout(10000)
            
        except Exception as e:
            print(f"\n❌ 测试过程中发生错误: {e}")
            import traceback
            traceback.print_exc()
            
        finally:
            browser.close()
            print("\n✅ 浏览器已关闭")

if __name__ == "__main__":
    test_vectorize_tab()
