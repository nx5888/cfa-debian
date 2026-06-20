#!/usr/bin/env python3
"""Parse _qvec.py --ripple output and display clearly"""
import json, re, sys

sys.stdout.reconfigure(encoding='utf-8')

with open(r'D:\workspace\_memory\_cache\_cfa_check.json', 'r', encoding='utf-8') as f:
    content = f.read()

# Strip loading progress lines
lines = content.split('\n')
clean_lines = [l for l in lines if not l.startswith('Loading') and l.strip()]
clean = '\n'.join(clean_lines)

m = re.search(r'\{[\s\S]*\}', clean)
if not m:
    print("No JSON found in output")
    sys.exit(1)

d = json.loads(m.group())
print(f"=== 查询: {d.get('query','?')[:60]}")
print(f"=== 耗时: {d.get('time','?')}s | 结果: {d.get('n',0)}条")
print()

for r in d.get('results', []):
    # Clean title of emoji
    title = r['title'].replace('\U0001f534','[红]').replace('\u2705','[绿]').replace('\u26a0\ufe0f','[橙')
    print(f"[{r['score']:.3f}] {title}")
    snippet = r.get('content_snippet','')[:150]
    print(f"   ├─ {snippet.replace(chr(10),' ')}")
    print(f"   └─ src={r.get('source','?')} | id={r.get('id','?')}")
    print()
