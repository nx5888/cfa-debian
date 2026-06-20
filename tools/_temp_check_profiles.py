import json
with open(r'C:\Users\Administrator\.qwenpaw\config.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

profiles = data.get('agents', {}).get('profiles', {})
print("=== profiles ===")
for name, profile in profiles.items():
    print(f"\n--- {name} ---")
    print(json.dumps(profile, ensure_ascii=False, indent=2)[:2000])
