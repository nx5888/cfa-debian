import json
with open(r'C:\Users\Administrator\.qwenpaw\config.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print("=== last_api ===")
print(json.dumps(data.get('last_api', {}), ensure_ascii=False, indent=2))
