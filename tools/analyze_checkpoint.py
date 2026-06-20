import json
from pathlib import Path

# Check the largest session
session_file = Path(r"D:\workspace\_memory_\knowledge_base\exports\qoder_sessions_full\c78885ce-b580-4138-94b2-a13b3b83d4bf.json")

with open(session_file, 'r', encoding='utf-8') as f:
    state = json.load(f)

# Print structure
print("Top-level keys:", list(state.keys()))
print()

# Check timeline
timeline = state.get('timeline', {})
print("Timeline keys:", list(timeline.keys()))
print()

# Check first checkpoint
checkpoints = timeline.get('checkpoints', [])
if checkpoints:
    first = checkpoints[0]
    print("First checkpoint keys:", list(first.keys()))
    print()
    
    # Print full first checkpoint
    print("First checkpoint content:")
    print(json.dumps(first, indent=2, ensure_ascii=False)[:2000])
