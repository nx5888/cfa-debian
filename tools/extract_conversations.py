import json
from pathlib import Path

sessions_dir = Path(r"D:\workspace\_memory_\knowledge_base\exports\qoder_sessions_full")
output_dir = Path(r"D:\workspace\_memory_\knowledge_base\exports\qoder_conversations")
output_dir.mkdir(parents=True, exist_ok=True)

# Get largest files (most likely to have the latest conversation)
sessions = sorted(sessions_dir.glob("*.json"), key=lambda x: x.stat().st_size, reverse=True)[:5]

for session_file in sessions:
    with open(session_file, 'r', encoding='utf-8') as f:
        state = json.load(f)
    
    # Extract checkpoints
    checkpoints = state.get('timeline', {}).get('checkpoints', [])
    
    if not checkpoints:
        continue
    
    # Get the latest checkpoint
    latest = checkpoints[-1]
    
    # Create conversation file
    output_file = output_dir / f"{session_file.stem}_conversation.json"
    
    conversation_data = {
        'session_id': state.get('sessionId'),
        'checkpoint_id': latest.get('checkpointId'),
        'epoch': latest.get('epoch'),
        'entries': []
    }
    
    # Extract entries
    entries = latest.get('entries', [])
    for entry in entries:
        conversation_data['entries'].append({
            'resource': entry.get('resource'),
            'state': entry.get('state'),
            'originalHash': entry.get('originalHash'),
            'currentHash': entry.get('currentHash')
        })
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(conversation_data, f, indent=2, ensure_ascii=False)
    
    print(f"Exported: {output_file.name}")
    print(f"  Checkpoints: {len(checkpoints)}")
    print(f"  Entries in latest: {len(entries)}")
    print()

print(f"\nDone. Exported to: {output_dir}")
