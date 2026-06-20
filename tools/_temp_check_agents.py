import json
with open(r'C:\Users\Administrator\.qwenpaw\config.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

agents = data.get('agents', {})
print("=== agents keys ===")
for k, v in agents.items():
    print(f'{k}: {type(v).__name__}')
    if isinstance(v, dict):
        for sk in v.keys():
            print(f'  -> {sk}')

# Check llm_routing in agents
llm_routing = agents.get('llm_routing', {})
print("\n=== agents.llm_routing ===")
print(json.dumps(llm_routing, ensure_ascii=False, indent=2))
