# _memory/ integrity check - PowerShell wrapper
# Delegates to the cross-platform Python implementation
$scriptDir = Split-Path -Parent $PSCommandPath
& python (Join-Path $scriptDir "_check.py")
