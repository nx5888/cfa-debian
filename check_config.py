import sys
sys.path.insert(0, 'deps_tools/_site')
import sqlite3, json

conn = sqlite3.connect('vector_db/chroma.sqlite3')
cur = conn.cursor()
cur.execute('SELECT config_json_str, schema_str FROM collections WHERE name="cfa_memory"')
row = cur.fetchone()

config_str = row[0]
schema_str = row[1]

cfg = json.loads(config_str)
schema = json.loads(schema_str)

# 检查 config
if 'embedding_function' in config_str:
    print('ERROR: embedding_function in config_json_str')
else:
    print('OK: no embedding_function in config_json_str')

# 检查 schema
if 'embedding_function' in schema_str:
    print('ERROR: embedding_function in schema_str')
else:
    print('OK: no embedding_function in schema_str')

conn.close()