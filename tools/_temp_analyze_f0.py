# -*- coding: utf-8 -*-
"""验证 F0 算法是否真有重叠问题"""
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    content = f.read()

# Find F0 code block
idx = content.find('def read_records_readonly')
start = content.rfind('```python', 0, idx)
end = content.find('```', start + 3)
code = content[start:end+3]

# Test with known file size for carry-overlap scenario
# File size = 200000, chunk=65536, READ_CHUNK*2 = 131072
# First read: bytes [68928, 200000), _offset=131072
# If entire chunk has no newline (carry = all, continue)
# Second read: _offset=131072, chunk_start=0, raw=[0,131072)
# _carry = [68928,200000) size 131072
# raw = [0,131072) size 131072  
# Combined: [68928,200000) + [0,131072) = [68928,200000) + [0,68928)?? NO
# Actually: carry = last 131072 bytes of file [68928,200000)
# raw = [0,131072) = bytes [0,131072)  
# But 131072 > 68928, so raw extends into [68928,131072) which IS in carry!
# OVERLAP: bytes [68928,131072) appear in both carry and raw!

print("=== F0 carry overlap analysis ===")
print("When _carry = entire chunk (no newline in 131072 bytes):")
print("  _carry covers [file_size-131072, file_size)")
print("  Next _offset = 131072")
print("  Next _chunk_start = max(0, file_size-131072-131072)")
print("  If file_size-262144 >= 0: raw=[file_size-262144, file_size-131072)")
print("  No overlap: _carry ends at file_size-131072, raw starts at file_size-262144")
print("Wait...")
file_size = 200000
print(f"\nFile size = {file_size}")
chunk_start = max(0, file_size - 0 - 131072)
print(f"Chunk 1: start={chunk_start}, size=131072, end={chunk_start+131072}")
# carry = bytes [chunk_start, chunk_start+131072) if no newlines

off = 131072
chunk_start2 = max(0, file_size - off - 131072)
print(f"Chunk 2: start={chunk_start2}, size=131072, end={chunk_start2+131072}")
print(f"Carry 1: [{chunk_start}, {chunk_start+131072})")
print(f"Raw   2: [{chunk_start2}, {chunk_start2+131072})")
print(f"Overlap: bytes [{max(chunk_start, chunk_start2)}, {min(chunk_start+131072, chunk_start2+131072)})")
overlap_start = max(chunk_start, chunk_start2)
overlap_end = min(chunk_start+131072, chunk_start2+131072)
if overlap_end > overlap_start:
    print(f"OVERLAP EXISTS: {overlap_end - overlap_start} bytes")
else:
    print("No overlap (adjacent)")
