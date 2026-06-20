import os, json
for root, dirs, files in os.walk(r'C:\Users\Administrator\.qwenpaw'):
    for f in files:
        if f.endswith('.json'):
            full = os.path.join(root, f)
            try:
                with open(full, 'r', encoding='utf-8') as fp:
                    data = json.load(fp)
                if 'models' in str(data).lower() or 'providers' in str(data).lower():
                    if isinstance(data, dict):
                        for k in data.keys():
                            if 'model' in k.lower() or 'provider' in k.lower():
                                print(f'{full}: {k}')
            except:
                pass
