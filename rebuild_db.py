import sys
sys.path.insert(0, 'deps_tools/_site')
import sqlite3, json

conn = sqlite3.connect('vector_db/chroma.sqlite3')
cur = conn.cursor()

# 删除 collection
cur.execute('DELETE FROM collections WHERE name="cfa_memory"')
conn.commit()
print('Deleted collection')

# 重新创建（不带 embedding）
import chromadb
db = chromadb.PersistentClient('vector_db')
col = db.create_collection('cfa_memory', embedding_function=None)
print('Created new collection')

conn.close()