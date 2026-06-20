import json
with open(r'C:\Users\Administrator\.qwenpaw\workspaces\default\agent.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

def find_keys(obj, target_keys, path=''):
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_path = f'{path}.{k}' if path else k
            if any(tk in k.lower() for tk in target_keys):
                print(f'{new_path}: {v}')
            find_keys(v, target_keys, new_path)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            find_keys(v, target_keys, f'{path}[{i}]')

find_keys(data, ['provider', 'model', 'active', 'llm'])
