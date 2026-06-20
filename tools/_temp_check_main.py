import json
with open(r'C:\Users\Administrator\.qwenpaw\config.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print("Main config top-level keys:")
for k in data.keys():
    print(f"  {k}")

# Check for providers in main config
for k in ['providers', 'models', 'llm_providers', 'model_providers']:
    if k in data:
        print(f"\nFound {k}:")
        print(json.dumps(data[k], ensure_ascii=False, indent=2))
