import json
with open(r'C:\Users\Administrator\.qwenpaw\workspaces\default\agent.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print("=== llm_routing ===")
print(json.dumps(data.get('llm_routing', {}), ensure_ascii=False, indent=2))

print("\n=== active_model ===")
print(json.dumps(data.get('active_model', {}), ensure_ascii=False, indent=2))
