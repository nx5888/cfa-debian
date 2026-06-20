# encoding: utf-8
"""更新 search_cache.json：添加拼音首字母索引"""
import sys, os, json
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_site')
if os.path.isdir(deps):
    sys.path.insert(0, os.path.normpath(deps))

from pypinyin import lazy_pinyin, Style

def py(text):
    return ''.join(lazy_pinyin(text, style=Style.FIRST_LETTER)).upper()

cache_file = r'D:\workspace\RTS-reference\rts-monitor\search_cache.json'

if not os.path.exists(cache_file):
    print(f'[ERR] 不存在: {cache_file}')
    sys.exit(1)

with open(cache_file, 'r', encoding='utf-8') as f:
    data = json.load(f)

cache = data.get('cache', [])
print(f'[IN] {len(cache)} 条')

for entry in cache:
    if len(entry) >= 2:
        initials = py(str(entry[1]))
        if len(entry) >= 4:
            entry[3] = initials
        else:
            entry.append(initials)

with open(cache_file, 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f'[OK] 已更新: {cache_file}')
samples = [e for e in cache if len(e) >= 4 and e[3]][:3]
for s in samples:
    print(f'  {s[1]:10s} -> {s[3]}')
