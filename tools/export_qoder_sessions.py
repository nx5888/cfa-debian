#!/usr/bin/env python3
"""Export QoderCN chat sessions to knowledge base"""

import json
import os
from pathlib import Path
from datetime import datetime

# Source directory
CHAT_DIR = Path(r"C:\Users\Administrator\AppData\Roaming\QoderCN\User\workspaceStorage\3379b6ab1c76714b22913d17e09129b9\chatEditingSessions")

# Output directory
OUTPUT_DIR = Path(r"D:\workspace\_memory_\knowledge_base\exports\qoder_sessions")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def export_session(session_dir):
    """Export a single chat session"""
    state_file = session_dir / "state.json"
    if not state_file.exists():
        return None
    
    # Read state.json
    with open(state_file, 'r', encoding='utf-8') as f:
        state = json.load(f)
    
    # Get session ID
    session_id = session_dir.name
    
    # Get modification time
    mtime = datetime.fromtimestamp(state_file.stat().st_mtime)
    
    # Extract conversation
    output_file = OUTPUT_DIR / f"{session_id}_{mtime.strftime('%Y%m%d_%H%M%S')}.md"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(f"# Qoder Session: {session_id}\n")
        f.write(f"Date: {mtime.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("---\n\n")
        
        # Write state content
        f.write("## State JSON\n\n")
        f.write("```json\n")
        f.write(json.dumps(state, indent=2, ensure_ascii=False))
        f.write("\n```\n")
    
    return output_file

def main():
    print("=" * 60)
    print("Export QoderCN Chat Sessions")
    print("=" * 60)
    print()
    
    # Get all sessions sorted by modification time
    sessions = []
    for session_dir in CHAT_DIR.iterdir():
        if session_dir.is_dir():
            state_file = session_dir / "state.json"
            if state_file.exists():
                mtime = state_file.stat().st_mtime
                sessions.append((mtime, session_dir))
    
    # Sort by time (newest first)
    sessions.sort(key=lambda x: x[0], reverse=True)
    
    print(f"Found {len(sessions)} sessions\n")
    
    # Export top 5 newest
    exported = []
    for mtime, session_dir in sessions[:5]:
        print(f"Exporting: {session_dir.name}")
        result = export_session(session_dir)
        if result:
            exported.append(result)
            print(f"  -> {result.name}")
    
    print(f"\nExported {len(exported)} sessions to: {OUTPUT_DIR}")
    print("=" * 60)

if __name__ == "__main__":
    main()
