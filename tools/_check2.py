import urllib.request, json

results = []

# Test 1: API health (no middleware processing)
try:
    r = urllib.request.urlopen('http://localhost:8899/api/health', timeout=10)
    data = json.loads(r.read())
    results.append(f"API health: {data.get('status', 'unknown')}")
except Exception as e:
    results.append(f"API health error: {e}")

# Test 2: Lazy sync status
try:
    r = urllib.request.urlopen('http://localhost:8899/api/vector/lazy-sync/status', timeout=10)
    data = json.loads(r.read())
    results.append(f"Lazy sync running: {data.get('running')}")
    results.append(f"Lazy sync msg: {data.get('message')}")
    results.append(f"Total syncs: {data.get('total_syncs')}")
except Exception as e:
    results.append(f"Lazy sync error: {e}")

# Test 3: HTML page with forced no-cache (to avoid 304)
try:
    req = urllib.request.Request('http://localhost:8899/', headers={
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache'
    })
    r = urllib.request.urlopen(req, timeout=15)
    ct = r.headers.get('content-type', '')
    html = r.read().decode('utf-8', errors='replace')
    results.append(f"\nHTML Content-Type: {ct}")
    results.append(f"HTML length: {len(html)}")
    results.append(f"Status: {r.status}")
    results.append(f"Widget present: {'cfa-approval-widget' in html}")
    results.append(f"Flash animation: {'cfa-flash' in html}")
    results.append(f"Poll interval: {'setInterval(poll,3000)' in html}")
except Exception as e:
    results.append(f"\nHTML check error: {e}")

# Test 4: Approval page
try:
    req = urllib.request.Request('http://localhost:8899/approval', headers={
        'Cache-Control': 'no-cache'
    })
    r = urllib.request.urlopen(req, timeout=15)
    html = r.read().decode('utf-8', errors='replace')
    results.append(f"\nApproval page length: {len(html)}")
    results.append(f"Has OP_MAP: {'OP_MAP' in html}")
    results.append(f"Has GATE_MAP: {'GATE_MAP' in html}")
except Exception as e:
    results.append(f"\nApproval error: {e}")

output = '\n'.join(results)
with open(r'D:\workspace\_memory_\tools\_result.txt', 'w', encoding='utf-8') as f:
    f.write(output)
