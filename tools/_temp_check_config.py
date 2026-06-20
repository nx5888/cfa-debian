import json
with open(r'C:\Users\Administrator\.qwenpaw\config.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

for k in data.keys():
    print(f'{k}: {type(data[k]).__name__}')
    if isinstance(data[k], dict):
        for sk in data[k].keys():
            if 'model' in sk.lower() or 'provider' in sk.lower() or 'llm' in sk.lower():
                print(f'  -> {sk}: {type(data[k][sk]).__name__}')
