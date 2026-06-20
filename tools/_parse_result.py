import json, re, sys

sys.stdout.reconfigure(encoding='utf-8')

with open(r'D:\workspace\_memory\tools\_test_result2.json', 'r', encoding='utf-8') as f:
    content = f.read()

m = re.search(r'\{[\s\S]*\}', content)
if m:
    d = json.loads(m.group())
    for r in d['results'][:8]:
        title = r['title'].replace('\U0001f534', '[红]').replace('\u2705', '[绿]').replace('\u26a0\ufe0f', '[橙]')
        print(f'{r["score"]:.3f} | {title}')
else:
    print("No JSON found in file")
