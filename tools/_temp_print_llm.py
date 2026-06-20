import json
with open(r'C:\Users\Administrator\.qwenpaw\workspaces\default\agent.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

llm = data.get('llm_routing', {})
print(json.dumps(llm, ensure_ascii=False, indent=2))
