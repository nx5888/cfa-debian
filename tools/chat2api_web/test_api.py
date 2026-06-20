#!/usr/bin/env python3
"""Test Chat2API connectivity"""
import urllib.request, json, sys

host = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8080'
secret = sys.argv[2] if len(sys.argv) > 2 else 'mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27'

# Test /v1/models with management secret
req = urllib.request.Request(f'{host}/v1/models',
    headers={'Authorization': f'Bearer {secret}', 'Content-Type': 'application/json'})
try:
    resp = urllib.request.urlopen(req, timeout=5)
    data = json.loads(resp.read())
    models = data.get('data', [])
    print(f'Models: {len(models)}')
    for m in models[:5]:
        print(f'  - {m.get("id")}')
except Exception as e:
    print(f'/v1/models error: {e}')

# Test Management API
req2 = urllib.request.Request(f'{host}/v0/management/providers',
    headers={'Authorization': f'Bearer {secret}', 'Content-Type': 'application/json'})
try:
    resp2 = urllib.request.urlopen(req2, timeout=5)
    providers = json.loads(resp2.read())
    print(f'Providers: {len(providers) if isinstance(providers, list) else 0}')
except Exception as e:
    print(f'/v0/management/providers error: {e}')
