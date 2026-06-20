import json
with open(r'C:\Users\Administrator\.qwenpaw\workspaces\default\agent.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Print top-level keys
print("Top-level keys:")
for k in data.keys():
    print(f"  {k}")

# Check if there's a models or providers list
for k in ['models', 'providers', 'available_models', 'model_list', 'llm_providers']:
    if k in data:
        print(f"\nFound {k}:")
        print(json.dumps(data[k], ensure_ascii=False, indent=2))
