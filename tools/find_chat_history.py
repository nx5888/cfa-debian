from pathlib import Path
import json

qoder_dir = Path(r"C:\Users\Administrator\AppData\Roaming\QoderCN")

# Find large files that might contain chat history
print("Searching for chat history files...")
print("=" * 60)

# Check IndexedDB
indexeddb = qoder_dir / "IndexedDB"
if indexeddb.exists():
    print(f"\nIndexedDB directory found:")
    for f in indexeddb.rglob("*"):
        if f.is_file() and f.stat().st_size > 10000:
            print(f"  {f.name} ({f.stat().st_size / 1024:.1f} KB)")

# Check Local Storage
local_storage = qoder_dir / "Local Storage"
if local_storage.exists():
    print(f"\nLocal Storage:")
    for f in local_storage.rglob("*"):
        if f.is_file():
            print(f"  {f.name} ({f.stat().st_size / 1024:.1f} KB)")

# Check workspaceStorage for state files
workspace = qoder_dir / "User" / "workspaceStorage"
if workspace.exists():
    print(f"\nWorkspace Storage state files:")
    for state_file in workspace.rglob("state.vscdb"):
        size = state_file.stat().st_size
        if size > 10000:
            print(f"  {state_file.parent.name}\\{state_file.name} ({size / 1024:.1f} KB)")

print("\n" + "=" * 60)
print("Done")
