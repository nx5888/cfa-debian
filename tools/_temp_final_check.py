import json
with open(r'C:\Users\Administrator\.qwenpaw\workspaces\default\agent.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print('=== llm_routing.providers ===')
for p in data.get('llm_routing', {}).get('providers', []):
    print(f'  ID: {p["id"]}, Name: {p["name"]}')
    for m in p.get('models', []):
        print(f'    - {m["id"]} ({m["name"]})')

print()
print('=== llm_routing.cloud ===')
print(json.dumps(data.get('llm_routing', {}).get('cloud', {}), ensure_ascii=False, indent=2))
