#!/usr/bin/env python3
# encoding: utf-8
"""Quick test: storm high priority policy (memo #4)"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _event_bus import (
    StormHighPriorityPolicy, set_storm_policy, get_storm_policy_status,
    _get_effective_policy, TokenBucket
)

print("=== Storm High Priority Policy Test (Memo #4) ===\n")

# Test 1: EXEMPT mode
r = set_storm_policy(StormHighPriorityPolicy.EXEMPT, reason="test")
assert r["current"] == "exempt" and r["effective"] == "exempt"
print(f"[PASS] 1. EXEMPT: {r['current']} / effective={r['effective']}")

# Test 2: DROP_WITH_SUMMARY mode
r = set_storm_policy(StormHighPriorityPolicy.DROP_WITH_SUMMARY, reason="test")
assert r["current"] == "drop_with_summary"
print(f"[PASS] 2. DROP:    {r['current']} / effective={r['effective']}")

# Test 3: AUTO low load -> EXEMPT
r = set_storm_policy(StormHighPriorityPolicy.AUTO, reason="test", cpu=50, mem=40)
assert r["effective"] == "exempt"
print(f"[PASS] 3. AUTO low: effective={r['effective']}")

# Test 4: AUTO high load -> DROP
r = set_storm_policy(StormHighPriorityPolicy.AUTO, reason="test", cpu=95, mem=95)
assert r["effective"] == "drop_with_summary"
print(f"[PASS] 4. AUTO high: effective={r['effective']}")

# Test 5: Status query
s = get_storm_policy_status()
assert "policy" in s and "effective" in s and "is_auto" in s
print(f"[PASS] 5. Status: {s}")

# Test 6: EXEMPT + storm -> high priority passes
set_storm_policy(StormHighPriorityPolicy.EXEMPT)
b = TokenBucket(10)
b.storm_mode = True
b._avg_rate = 100  # Prevent _check_storm from exiting storm_mode
h = b.try_acquire("rts_signal", 8)  # high priority
l = b.try_acquire("log", 3)         # low priority
assert h == True and l == False, f"Expected h=True,l=False but got h={h},l={l}"
print(f"[PASS] 6. EXEMPT+storm: high={h}, low={l}")

# Test 7: DROP + storm -> all dropped
set_storm_policy(StormHighPriorityPolicy.DROP_WITH_SUMMARY)
b2 = TokenBucket(10)
b2.storm_mode = True
b2._avg_rate = 100  # Keep storm active
h2 = b2.try_acquire("rts_signal", 8)
l2 = b2.try_acquire("log", 3)
assert h2 == False and l2 == False
print(f"[PASS] 7. DROP+storm:   high={h2}, low={l2}")

# Test 8: Audit function called
audit_log = []
def mock_audit(op, actor, data):
    audit_log.append({"op": op, "actor": actor, "data": data})

set_storm_policy(StormHighPriorityPolicy.EXEMPT, reason="manual", audit_func=mock_audit)
assert len(audit_log) == 1 and audit_log[0]["op"] == "storm_policy_changed"
print(f"[PASS] 8. Audit: {audit_log[0]['op']} recorded")

# Test 9: Previous tracked
r = set_storm_policy(StormHighPriorityPolicy.DROP_WITH_SUMMARY, reason="test")
assert r["previous"] == "exempt"
print(f"[PASS] 9. Previous tracked: {r['previous']} -> {r['current']}")

# Reset
set_storm_policy(StormHighPriorityPolicy.AUTO, cpu=30, mem=40)

print(f"\n=== 9/9 PASS ===")
