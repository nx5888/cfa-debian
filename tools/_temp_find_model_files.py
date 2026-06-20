import os
for root, dirs, files in os.walk(r'C:\Users\Administrator\.qwenpaw'):
    for f in files:
        if 'model' in f.lower() or 'provider' in f.lower():
            full = os.path.join(root, f)
            if full.endswith(('.json', '.yaml', '.yml', '.toml')):
                print(full)
