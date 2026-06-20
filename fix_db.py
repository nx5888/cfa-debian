import sys
sys.path.insert(0, 'deps_tools/_site')
import sqlite3, json, re

conn = sqlite3.connect('vector_db/chroma.sqlite3')
cur = conn.cursor()

# 获取当前配置
cur.execute("SELECT id, name, config_json_str, schema_str FROM collections WHERE name='cfa_memory'")
row = cur.fetchone()
if row:
    config_str = row[2]
    schema_str = row[3]

    # 清理 config_json_str
    config = json.loads(config_str)
    if 'defaults' in config and 'float_list' in config['defaults']:
        if 'vector_index' in config['defaults']['float_list']:
            ef = config['defaults']['float_list']['vector_index'].get('config', {})
            if 'embedding_function' in ef:
                del ef['embedding_function']
            if 'keys' in config and '#embedding' in config['keys']:
                keys_ef = config['keys']['#embedding'].get('float_list', {}).get('vector_index', {}).get('config', {})
                if 'embedding_function' in keys_ef:
                    del keys_ef['embedding_function']

    new_config = json.dumps(config)

    # 清理 schema_str - 完全移除 #embedding 配置
    schema = json.loads(schema_str)
    if 'keys' in schema:
        if '#embedding' in schema['keys']:
            del schema['keys']['#embedding']

    new_schema = json.dumps(schema)

    cur.execute("UPDATE collections SET config_json_str=?, schema_str=? WHERE id=?", (new_config, new_schema, row[0]))
    conn.commit()
    print("Configuration updated")
else:
    print("Collection not found")

conn.close()