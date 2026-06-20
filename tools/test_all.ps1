$urls = @(
    # 页面测试
    "http://127.0.0.1:8899/",
    "http://127.0.0.1:8899/memory.html",
    "http://127.0.0.1:8899/config.html",
    
    # 基础状态API
    "http://127.0.0.1:8899/api/health",
    "http://127.0.0.1:8899/api/status/memory",
    "http://127.0.0.1:8899/api/status/vector",
    "http://127.0.0.1:8899/api/status/cache",
    "http://127.0.0.1:8899/api/status/license",
    "http://127.0.0.1:8899/api/status/fcg",
    
    # TAB 2: 向量化API
    "http://127.0.0.1:8899/api/vector/l4-stats",
    
    # TAB 6: 技能管理API
    "http://127.0.0.1:8899/api/skills/list",
    
    # TAB 7: 千问管理API
    "http://127.0.0.1:8899/api/qwen/stats",
    
    # TAB 8: 检索系统API
    "http://127.0.0.1:8899/api/search/diagnostics",
    "http://127.0.0.1:8899/api/search/index-status",
    
    # 配置API
    "http://127.0.0.1:8899/api/memory/list",
    "http://127.0.0.1:8899/api/config/basic",
    "http://127.0.0.1:8899/api/config/templates",
    "http://127.0.0.1:8899/api/config/tabs"
)

$success = 0
$fail = 0

Write-Host "`n=== CFA GUI Complete Test ===`n"

foreach ($url in $urls) {
    try {
        $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5
        if ($r.StatusCode -eq 200) {
            Write-Host "✅ $($url.Replace('http://127.0.0.1:8899','')): 200 ($($r.Content.Length)bytes)"
            $success++
        } else {
            Write-Host "❌ $($url.Replace('http://127.0.0.1:8899','')): $($r.StatusCode)"
            $fail++
        }
    } catch {
        Write-Host "❌ $($url.Replace('http://127.0.0.1:8899','')): $($_.Exception.Message)"
        $fail++
    }
}

Write-Host "`n=== Test Summary ==="
Write-Host "Total: $($success + $fail)"
Write-Host "Passed: $success"
Write-Host "Failed: $fail"

if ($fail -eq 0) {
    Write-Host "`n🎉 All tests passed!" -ForegroundColor Green
} else {
    Write-Host "`n⚠️  $fail tests failed" -ForegroundColor Yellow
}
