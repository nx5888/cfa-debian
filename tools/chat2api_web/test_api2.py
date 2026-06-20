#!/usr/bin/env python3
"""Debug Chat2API Management API response"""
import urllib.request, json, sys, ssl

host = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8080'
secret = sys.argv[2] if len(sys.argv) > 2 else 'mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27'

ctx = ssl._create_unverified_context()

for path in ['/v0/management/providers', '/v0/management/accounts', '/v0/management/proxy/status']:
    url = f'{host}{path}'
    req = urllib.request.Request(url,
        headers={'Authorization': f'Bearer {secret}', 'Accept': 'application/json'})
    try:
        resp = urllib.request.urlopen(req, context=ctx, timeout=10)
        raw = resp.read()
        data = json.loads(raw)
        print(f'\n=== {path} ===')
        print(f'Status: {resp.status}')
        print(f'Type: {type(data).__name__}')
        if isinstance(data, list):
            print(f'Items: {len(data)}')
            if data:
                print(json.dumps(data[0], indent=2, ensure_ascii=False)[:500])
        elif isinstance(data, dict):
            # Check if there's a 'data' wrapper
            if 'data' in data:
                d = data['data']
                print(f'data wrapper: type={type(d).__name__}, len={len(d) if isinstance(d, list) else "N/A"}')
            else:
                print(json.dumps(data, indent=2, ensure_ascii=False)[:500])
        else:
            print(f'Raw: {data}')
    except urllib.error.HTTPError as e:
        print(f'\n=== {path} === HTTP {e.code}')
        print(e.read().decode()[:300])
    except Exception as e:
        print(f'\n=== {path} === Error: {e}')
