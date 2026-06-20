import json
with open(r'C:\Users\Administrator\.qwenpaw\config.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Check tools section
print("=== tools keys ===")
if 'tools' in data:
    for k, v in data['tools'].items():
        if isinstance(v, dict):
            print(f"  {k}: {list(v.keys())}")
        else:
            print(f"  {k}: {type(v).__name__}")

# Check mcp section
print("\n=== mcp keys ===")
if 'mcp' in data:
    print(json.dumps(data['mcp'], ensure_ascii=False, indent=2))

# Check agents section
print("\n=== agents keys ===")
if 'agents' in data:
    for k, v in data['agents'].items():
        if isinstance(v, dict):
            print(f"  {k}: {list(v.keys())}")
        else:
            print(f"  {k}: {type(v).__name__}")
