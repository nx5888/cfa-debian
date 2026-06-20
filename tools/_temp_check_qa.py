import json
with open(r'C:\Users\Administrator\.qwenpaw\workspaces\QwenPaw_QA_Agent_0.2\agent.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print('=== llm_routing ===')
print(json.dumps(data.get('llm_routing', {}), ensure_ascii=False, indent=2))
