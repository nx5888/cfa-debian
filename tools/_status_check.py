import urllib.request, json, sys

results = []

# Check lazy sync status
try:
    r = urllib.request.urlopen('http://localhost:8899/api/vector/lazy-sync/status', timeout=10)
    data = json.loads(r.read())
    results.append("=== Lazy Sync Status ===")
    for k, v in data.items():
        results.append(f"  {k}: {v}")
except Exception as e:
    results.append(f"Lazy sync error: {e}")

# Check widget injection
try:
    r = urllib.request.urlopen('http://localhost:8899/', timeout=10)
    html = r.read().decode('utf-8', errors='replace')
    results.append(f"\n=== Widget Check ===")
    results.append(f"  Widget injected: {'cfa-approval-widget' in html}")
    results.append(f"  Flash animation: {'cfa-flash' in html}")
    results.append(f"  HTML length: {len(html)}")
except Exception as e:
    results.append(f"Widget check error: {e}")

# Check approval page
try:
    r = urllib.request.urlopen('http://localhost:8899/approval', timeout=10)
    html = r.read().decode('utf-8', errors='replace')
    results.append(f"\n=== Approval Page ===")
    results.append(f"  Has OP_MAP: {'OP_MAP' in html}")
    results.append(f"  Has GATE_MAP: {'GATE_MAP' in html}")
    results.append(f"  HTML length: {len(html)}")
except Exception as e:
    results.append(f"Approval page error: {e}")

output = '\n'.join(results)
with open(r'D:\workspace\_memory_\tools\_result.txt', 'w', encoding='utf-8') as f:
    f.write(output)
