import sys
sys.path.insert(0, 'deps_tools/_site')
import chromadb

db = chromadb.PersistentClient('vector_db')

# 删除旧的
try:
    db.delete_collection('cfa_memory')
    print('Deleted old collection')
except:
    pass

# 创建新的，不带任何 embedding
col = db.create_collection('cfa_memory', embedding_function=None)
print('Created new collection')

# 验证
print('Count:', col.count())