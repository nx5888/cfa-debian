import json
from pathlib import Path

chat_dir = Path(r"C:\Users\Administrator\AppData\Roaming\QoderCN\User\workspaceStorage\3379b6ab1c76714b22913d17e09129b9\chatEditingSessions")
output_dir = Path(r"D:\workspace\_memory_\knowledge_base\exports\qoder_sessions_full")
output_dir.mkdir(parents=True, exist_ok=True)

result = []

for session_dir in sorted(chat_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
    state_file = session_dir / "state.json"
    if not state_file.exists():
        continue
    
    with open(state_file, 'r', encoding='utf-8') as f:
        state = json.load(f)
    
    # Check if has conversation
    linear_history = state.get('linearHistory', [])
    timeline = state.get('timeline', {})
    checkpoints = timeline.get('checkpoints', [])
    
    has_conversation = len(linear_history) > 0 or len(checkpoints) > 0
    
    result.append({
        'session_id': session_dir.name,
        'mtime': session_dir.stat().st_mtime,
        'linearHistory_count': len(linear_history),
        'checkpoints_count': len(checkpoints),
        'has_conversation': has_conversation,
        'file_size_kb': state_file.stat().st_size / 1024
    })
    
    # Export if has conversation
    if has_conversation:
        output_file = output_dir / f"{session_dir.name}.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=2, ensure_ascii=False)

# Print summary
print(f"Total sessions: {len(result)}")
print(f"Sessions with conversation: {sum(1 for r in result if r['has_conversation'])}")
print()

for r in result[:10]:
    status = "HAS CONVERSATION" if r['has_conversation'] else "empty"
    print(f"{r['session_id'][:12]}... | {r['file_size_kb']:.0f}KB | linearHistory: {r['linearHistory_count']} | checkpoints: {r['checkpoints_count']} | {status}")

print(f"\nExported to: {output_dir}")
