import json
with open(r'C:\Users\Administrator\.qwenpaw\workspaces\default\agent.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Check running section
print("=== running keys ===")
if 'running' in data:
    for k, v in data['running'].items():
        if isinstance(v, dict):
            print(f"  {k}: {list(v.keys())[:10]}")
        else:
            print(f"  {k}: {type(v).__name__}")

# Check if there's a models list anywhere
def find_all_keys(obj, path=''):
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_path = f'{path}.{k}' if path else k
            if 'model' in k.lower() or 'provider' in k.lower():
                if isinstance(v, (list, dict)):
                    print(f'  {new_path}: {type(v).__name__} ({len(v) if isinstance(v, list) else "dict"})')
                else:
                    print(f'  {new_path}: {v}')
            find_all_keys(v, new_path)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            find_all_keys(v, f'{path}[{i}]')

find_all_keys(data)
