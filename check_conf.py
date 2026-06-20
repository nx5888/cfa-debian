import sys
sys.path.insert(0, 'deps_tools/_site')
import sqlite3
conn = sqlite3.connect('vector_db/chroma.sqlite3')
cur = conn.cursor()
cur.execute('SELECT config_json_str FROM collections WHERE name="cfa_memory"')
config = cur.fetchone()[0]
print('Has embedding_function:', 'embedding_function' in config)
print(config[:500])
conn.close()