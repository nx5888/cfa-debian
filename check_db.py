import sys
sys.path.insert(0, 'deps_tools/_site')
import sqlite3
conn = sqlite3.connect('vector_db/chroma.sqlite3')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
print('Tables:', cur.fetchall())

# 查看 collection 表
cur.execute("SELECT * FROM collections")
for row in cur.fetchall():
    print('Collection:', row)
conn.close()