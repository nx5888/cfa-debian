# -*- coding: utf-8 -*-
lines = open(r'D:\_memory_\.git\logs\HEAD', 'r', encoding='utf-8', errors='replace').readlines()
for l in lines[-20:]:
    parts = l.strip().split(' ')
    if len(parts) >= 6:
        print(' '.join(parts[4:6]), parts[6] if len(parts) > 6 else '')
