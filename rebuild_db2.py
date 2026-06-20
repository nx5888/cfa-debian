import sys
sys.path.insert(0, 'deps_tools/_site')
import sqlite3, json

conn = sqlite3.connect('vector_db/chroma.sqlite3')
cur = conn.cursor()

# 读取并清理配置
cur.execute('SELECT id, config_json_str, schema_str FROM collections WHERE name="cfa_memory"')
row = cur.fetchone()
if not row:
    print("Collection not found")
    exit(1)

col_id, config_str, schema_str = row

# 清理 config_json_str 中的 embedding_function
config = json.loads(config_str)
if 'defaults' in config and 'float_list' in config['defaults']:
    if 'vector_index' in config['defaults']['float_list']:
        vi = config['defaults']['float_list']['vector_index']
        if 'config' in vi and 'embedding_function' in vi['config']:
            del vi['config']['embedding_function']
        if 'keys' in config and '#embedding' in config['keys']:
            ke = config['keys']['#embedding']
            if 'float_list' in ke and 'vector_index' in ke['float_list']:
                if 'config' in ke['float_list']['vector_index']:
                    del ke['float_list']['vector_index']['config']['embedding_function']

# 清理 schema_str 中的 #embedding
schema = json.loads(schema_str)
if 'keys' in schema and '#embedding' in schema['keys']:
    del schema['keys']['#embedding']

# 保存
cur.execute('UPDATE collections SET config_json_str=?, schema_str=? WHERE id=?',
           (json.dumps(config), json.dumps(schema), col_id))
conn.commit()
print("Config cleaned")
conn.close()