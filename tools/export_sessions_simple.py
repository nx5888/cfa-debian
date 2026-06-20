import json
from pathlib import Path
from datetime import datetime

CHAT_DIR = Path(r"C:\Users\Administrator\AppData\Roaming\QoderCN\User\workspaceStorage\3379b6ab1c76714b22913d17e09129b9\chatEditingSessions")
OUTPUT_DIR = Path(r"D:\workspace\_memory_\knowledge_base\exports\qoder_sessions")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

result_file = OUTPUT_DIR.parent / "export_result.txt"

with open(result_file, 'w', encoding='utf-8') as rf:
    rf.write("Export Log\n")
    rf.write("=" * 60 + "\n\n")
    
    # Get sessions
    sessions = []
    for session_dir in CHAT_DIR.iterdir():
        if session_dir.is_dir():
            state_file = session_dir / "state.json"
            if state_file.exists():
                mtime = state_file.stat().st_mtime
                sessions.append((mtime, session_dir))
    
    sessions.sort(key=lambda x: x[0], reverse=True)
    
    rf.write(f"Found {len(sessions)} sessions\n\n")
    
    # Export top 3
    for mtime, session_dir in sessions[:3]:
        session_id = session_dir.name
        output_file = OUTPUT_DIR / f"{session_id}_{datetime.fromtimestamp(mtime).strftime('%Y%m%d_%H%M%S')}.md"
        
        try:
            with open(session_dir / "state.json", 'r', encoding='utf-8') as f:
                state = json.load(f)
            
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(f"# Session: {session_id}\n")
                f.write(f"Date: {datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                f.write("```json\n")
                f.write(json.dumps(state, indent=2, ensure_ascii=False)[:50000])  # Limit size
                f.write("\n```\n")
            
            rf.write(f"OK: {output_file.name}\n")
        except Exception as e:
            rf.write(f"FAIL: {session_id} - {e}\n")
    
    rf.write("\nDone\n")

print(f"Result: {result_file}")
