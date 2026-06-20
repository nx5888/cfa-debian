#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA Reverse Validator - Code to Documentation Mapping Engine

Features:
1. Build bidirectional mapping: code files <-> documentation chapters
2. Detect code changes and generate structured update suggestions
3. Not just "needs audit", but "what to update and where"
4. Output .json for AI or human consumption

Usage:
  python reverse_validator.py --scan              # Scan and build mapping
  python reverse_validator.py --check-changes     # Detect changes and generate suggestions
  python reverse_validator.py --show-map          # Show mapping relationships
  python reverse_validator.py --export-map        # Export mapping index
"""

import os
import sys
import json
import re
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional

# CFA Four Core Principles Alignment
# 1. Self-bootstrapping: Only Python standard library
# 2. Portability: Dynamic project root detection
# 3. Cross-system: Windows/Linux/macOS compatible
# 4. Cross-framework: Generic mapping engine

def _find_project_root() -> Path:
    """Dynamic project root detection (portable)"""
    current = Path(__file__).resolve().parent
    
    for _ in range(5):
        if (current / ".git").exists():
            return current
        if (current / "_memory").exists():
            return current
        if (current / "_memory_").exists():
            return current
        if (current / "tools").exists() and (current / "tools" / "DEVELOP.md").exists():
            return current.parent
        
        current = current.parent
        if current == current.parent:
            break
    
    return Path(__file__).resolve().parent.parent

REPO_ROOT = _find_project_root()

# Compatible with _memory and _memory_ directory structures
if (REPO_ROOT / "_memory" / "tools").exists():
    TOOLS_DIR = REPO_ROOT / "_memory" / "tools"
elif (REPO_ROOT / "_memory_" / "tools").exists():
    TOOLS_DIR = REPO_ROOT / "_memory_" / "tools"
else:
    TOOLS_DIR = Path(__file__).resolve().parent

DEVELOP_MD = TOOLS_DIR / "DEVELOP.md"
MAP_INDEX_FILE = TOOLS_DIR / ".code_doc_map.json"
SUGGESTIONS_FILE = TOOLS_DIR / ".doc_update_suggestions.json"


class ReverseValidator:
    """Reverse Validation Engine"""
    
    def __init__(self):
        self.repo_root = REPO_ROOT
        self.tools_dir = TOOLS_DIR
        self.develop_md = DEVELOP_MD
        self.map_index = self._load_map_index()
        
    def _load_map_index(self) -> Dict:
        """Load mapping index"""
        if MAP_INDEX_FILE.exists():
            with open(MAP_INDEX_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"mapping": {}, "last_scan": None}
    
    def _save_map_index(self):
        """Save mapping index"""
        self.map_index["last_scan"] = datetime.now().isoformat()
        with open(MAP_INDEX_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.map_index, f, ensure_ascii=False, indent=2)
    
    def scan_develop_md(self) -> Dict[str, dict]:
        """Scan DEVELOP.md to extract chapter-file mappings"""
        print("=" * 60)
        print("Scanning DEVELOP.md for code-documentation mapping")
        print("=" * 60)
        
        with open(self.develop_md, 'r', encoding='utf-8') as f:
            content = f.read()
        
        mapping = {}
        
        # Simplified matching: scan chapter by chapter
        lines = content.split('\n')
        i = 0
        while i < len(lines):
            line = lines[i]
            
            # Match chapter title: ### 3.x `filename.py` - Name
            chapter_match = re.match(r'### (\d+\.\d+)\s+`([^`]+)`\s+.+?\s+(.+)', line)
            if chapter_match:
                chapter_id = chapter_match.group(1)
                file_name = chapter_match.group(2)
                chapter_name = chapter_match.group(3).strip()
                
                # Search for location info (up to 5 lines down)
                file_path = None
                line_count = 0
                for j in range(i+1, min(i+6, len(lines))):
                    # Compatible with or without line count
                    pos_match = re.search(r'\*\*Location\*\*:?\s*`([^`]+)`(?:\s*\((\d+)\s*lines?\))?', lines[j], re.IGNORECASE)
                    if not pos_match:
                        pos_match = re.search(r'\*\*位置\*\*：`([^`]+)`(?:\s*\((\d+)行\))?', lines[j])
                    if pos_match:
                        file_path = pos_match.group(1)
                        line_count = int(pos_match.group(2)) if pos_match.group(2) else 0
                        break
                
                if file_path:
                    # Extract chapter content (until next ###)
                    section_lines = []
                    for j in range(i+1, len(lines)):
                        if lines[j].startswith('### ') or lines[j].startswith('## 11.'):
                            break
                        section_lines.append(lines[j])
                    section_content = '\n'.join(section_lines)
                    
                    # Extract APIs and functions
                    apis = self._extract_apis(section_content)
                    functions = self._extract_functions(section_content)
                    
                    mapping[file_name] = {
                        "chapter_id": chapter_id,
                        "chapter_name": chapter_name,
                        "file_path": file_path,
                        "line_count": line_count,
                        "apis": apis,
                        "functions": functions,
                        "section_preview": section_content[:200]
                    }
                    
                    print(f"  [OK] {chapter_id} {file_name} -> {chapter_name}")
            
            i += 1
        
        # Update index
        self.map_index["mapping"] = mapping
        self._save_map_index()
        
        print(f"\nScan complete: {len(mapping)} mappings")
        return mapping
    
    def _extract_apis(self, section_content: str) -> List[str]:
        """Extract API interface list"""
        apis = []
        
        # Match bash code blocks
        bash_pattern = r'```bash\n(.*?)```'
        for match in re.finditer(bash_pattern, section_content, re.DOTALL):
            bash_content = match.group(1)
            # Extract python commands
            for line in bash_content.split('\n'):
                line = line.strip()
                if line.startswith('python ') or line.startswith('python3 '):
                    # Extract command description
                    comment = ''
                    if '#' in line:
                        comment = line.split('#', 1)[1].strip()
                        line = line.split('#', 1)[0].strip()
                    apis.append({"command": line, "description": comment})
        
        return apis
    
    def _extract_functions(self, section_content: str) -> List[str]:
        """Extract core function list"""
        functions = []
        
        # Match "- " prefixed function descriptions
        func_pattern = r'^-\s+(.+?)$'
        for match in re.finditer(func_pattern, section_content, re.MULTILINE):
            func = match.group(1).strip()
            if len(func) > 10 and len(func) < 100:
                functions.append(func)
        
        return functions[:10]
    
    def detect_code_changes(self) -> List[dict]:
        """Detect code changes (using Git or file mtime)"""
        print("\n" + "=" * 60)
        print("Detecting code changes")
        print("=" * 60)
        
        changes = []
        
        # Try using Git
        try:
            import subprocess
            result = subprocess.run(
                ["git", "diff", "--name-only", "HEAD~1"],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=10
            )
            
            if result.returncode == 0:
                files = result.stdout.strip().split('\n')
                for file in files:
                    if file.endswith('.py') and file.strip():
                        changes.append({
                            "file": file.strip(),
                            "change_type": "modified",
                            "detection_method": "git"
                        })
                print(f"  [OK] Git detection: {len(changes)} files changed")
                return changes
        except:
            pass
        
        # Fallback: mtime-based detection (files modified in last hour)
        import time
        one_hour_ago = time.time() - 3600
        
        for py_file in self.tools_dir.glob("*.py"):
            if py_file.stat().st_mtime > one_hour_ago:
                changes.append({
                    "file": str(py_file.relative_to(self.repo_root)),
                    "change_type": "modified",
                    "detection_method": "mtime"
                })
        
        print(f"  [WARN] mtime detection: {len(changes)} files changed (last 1 hour)")
        return changes
    
    def generate_suggestions(self, changed_files: List[dict]) -> List[dict]:
        """Generate documentation update suggestions"""
        print("\n" + "=" * 60)
        print("Generating documentation update suggestions")
        print("=" * 60)
        
        suggestions = []
        
        for change in changed_files:
            file_path = change["file"]
            file_name = Path(file_path).name
            
            # Find mapping
            if file_name in self.map_index["mapping"]:
                mapping = self.map_index["mapping"][file_name]
                
                # Read changed file and analyze
                full_path = self.repo_root / file_path
                if full_path.exists():
                    file_analysis = self._analyze_file_changes(full_path)
                    
                    suggestion = {
                        "file": file_path,
                        "chapter_id": mapping["chapter_id"],
                        "chapter_name": mapping["chapter_name"],
                        "change_type": change["change_type"],
                        "suggestions": self._generate_specific_suggestions(
                            mapping, file_analysis
                        ),
                        "priority": self._calculate_priority(file_analysis),
                        "timestamp": datetime.now().isoformat()
                    }
                    
                    suggestions.append(suggestion)
                    
                    print(f"  [DOC] {file_name}")
                    print(f"      Chapter: {mapping['chapter_id']} {mapping['chapter_name']}")
                    print(f"      Suggestions: {len(suggestion['suggestions'])} items")
                    print(f"      Priority: {suggestion['priority']}")
        
        # Save suggestions
        with open(SUGGESTIONS_FILE, 'w', encoding='utf-8') as f:
            json.dump({
                "generated_at": datetime.now().isoformat(),
                "total_suggestions": len(suggestions),
                "suggestions": suggestions
            }, f, ensure_ascii=False, indent=2)
        
        print(f"\nSuggestions saved: {SUGGESTIONS_FILE}")
        return suggestions
    
    def _analyze_file_changes(self, file_path: Path) -> dict:
        """Analyze file changes (functions/APIs/lines)"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Count functions
            func_count = len(re.findall(r'^def\s+\w+', content, re.MULTILINE))
            
            # Count classes
            class_count = len(re.findall(r'^class\s+\w+', content, re.MULTILINE))
            
            # Total lines
            line_count = len(content.split('\n'))
            
            # Extract function names
            functions = re.findall(r'^def\s+(\w+)', content, re.MULTILINE)
            
            return {
                "function_count": func_count,
                "class_count": class_count,
                "line_count": line_count,
                "functions": functions[:20]
            }
        except:
            return {}
    
    def _generate_specific_suggestions(self, mapping: dict, file_analysis: dict) -> List[str]:
        """Generate specific documentation update suggestions"""
        suggestions = []
        
        # Based on line count changes
        doc_lines = mapping["line_count"]
        actual_lines = file_analysis.get("line_count", 0)
        
        if actual_lines > 0 and doc_lines > 0 and abs(actual_lines - doc_lines) > doc_lines * 0.1:
            suggestions.append(
                f"[LINES] Code lines changed: doc records {doc_lines}, actual {actual_lines} -> Suggest updating line count"
            )
        
        # Based on function changes
        doc_functions = mapping.get("functions", [])
        actual_functions = file_analysis.get("functions", [])
        
        new_functions = set(actual_functions) - set(doc_functions)
        if new_functions:
            suggestions.append(
                f"[NEW] New functions: {', '.join(list(new_functions)[:5])} -> Suggest adding to Core Functions section"
            )
        
        # Based on API changes
        if mapping.get("apis"):
            suggestions.append(
                f"[API] Check API interfaces: doc records {len(mapping['apis'])} commands -> Verify if still valid"
            )
        
        # General suggestion
        suggestions.append(
            f"[VERIFY] Verify chapter {mapping['chapter_id']} {mapping['chapter_name']} responsibilities match actual implementation"
        )
        
        return suggestions
    
    def _calculate_priority(self, file_analysis: dict) -> str:
        """Calculate priority"""
        line_count = file_analysis.get("line_count", 0)
        func_count = file_analysis.get("function_count", 0)
        
        if line_count > 500 or func_count > 20:
            return "HIGH (core module)"
        elif line_count > 200 or func_count > 10:
            return "MEDIUM (important module)"
        else:
            return "LOW (auxiliary module)"
    
    def show_mapping(self):
        """Show mapping relationships"""
        print("=" * 60)
        print("Code-Documentation Mapping")
        print("=" * 60)
        
        if not self.map_index["mapping"]:
            print("[INFO] Mapping index is empty, run --scan first")
            return
        
        for file_name, mapping in self.map_index["mapping"].items():
            print(f"\n[FILE] {file_name}")
            print(f"   Chapter: {mapping['chapter_id']} {mapping['chapter_name']}")
            print(f"   Path: {mapping['file_path']}")
            print(f"   Lines: {mapping['line_count']}")
            if mapping.get('apis'):
                print(f"   APIs: {len(mapping['apis'])}")
    
    def export_map(self):
        """Export mapping index"""
        if not self.map_index["mapping"]:
            print("[INFO] Mapping index is empty, run --scan first")
            return
        
        export_file = self.tools_dir / "code_doc_map_export.json"
        with open(export_file, 'w', encoding='utf-8') as f:
            json.dump(self.map_index, f, ensure_ascii=False, indent=2)
        
        print(f"Mapping index exported: {export_file}")


def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA Reverse Validation Engine")
    parser.add_argument("--scan", action="store_true", help="Scan DEVELOP.md to build mapping")
    parser.add_argument("--check-changes", action="store_true", help="Detect changes and generate suggestions")
    parser.add_argument("--show-map", action="store_true", help="Show mapping relationships")
    parser.add_argument("--export-map", action="store_true", help="Export mapping index")
    
    args = parser.parse_args()
    
    validator = ReverseValidator()
    
    if args.scan:
        validator.scan_develop_md()
    elif args.check_changes:
        # Scan first if mapping is empty
        if not validator.map_index["mapping"]:
            validator.scan_develop_md()
        
        # Detect changes
        changes = validator.detect_code_changes()
        if changes:
            # Generate suggestions
            suggestions = validator.generate_suggestions(changes)
            
            print(f"\n{'='*60}")
            print("Reverse validation complete")
            print(f"{'='*60}")
            print(f"   Changed files: {len(changes)}")
            print(f"   Generated suggestions: {len(suggestions)}")
            print(f"   Suggestions file: {SUGGESTIONS_FILE}")
        else:
            print("\n[INFO] No code changes detected")
    elif args.show_map:
        validator.show_mapping()
    elif args.export_map:
        validator.export_map()
    else:
        # Default: run full workflow
        print("CFA Reverse Validation Engine")
        print("=" * 60)
        
        # Scan
        if not validator.map_index["mapping"]:
            validator.scan_develop_md()
        
        # Detect changes
        changes = validator.detect_code_changes()
        
        if changes:
            # Generate suggestions
            validator.generate_suggestions(changes)
        else:
            print("\n[INFO] No code changes detected")
        
        # Show mapping
        validator.show_mapping()


if __name__ == "__main__":
    main()
