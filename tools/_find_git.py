import os, sys

# Check PATH
for p in os.environ.get('PATH','').split(';'):
    exe = os.path.join(p, 'git.exe')
    if os.path.exists(exe):
        print('Found in PATH:', exe)

# Check common locations
for loc in [
    r'C:\Program Files\Git\bin\git.exe',
    r'C:\Program Files\Git\cmd\git.exe',
    r'C:\Program Files (x86)\Git\bin\git.exe',
    r'C:\Users\Administrator\AppData\Local\Programs\Git\bin\git.exe',
]:
    if os.path.exists(loc):
        print('Found at:', loc)

# Check QwenPaw dir
qdir = r'D:\Program Files\QwenPaw'
if os.path.exists(qdir):
    for root, dirs, files in os.walk(qdir):
        for f in files:
            if f.lower() == 'git.exe':
                print('Found QwenPaw git:', os.path.join(root, f))

print('Search complete')
print('Git not found on system')
