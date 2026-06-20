import json
with open(r'C:\Users\Administrator\.qwenpaw\config.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Check all nested structures for any providers list
def find_providers(obj, path=''):
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_path = f'{path}.{k}' if path else k
            if k.lower() in ['providers', 'models', 'model_list', 'available_models']:
                print(f'{new_path}: {type(v).__name__} = {json.dumps(v, ensure_ascii=False)[:500]}')
            find_providers(v, new_path)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            find_providers(v, f'{path}[{i}]')

find_providers(data)
