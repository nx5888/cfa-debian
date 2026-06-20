Get-Process python | Where-Object { $_.MainWindowTitle -like '*Qwen*' -or $_.MainWindowTitle -like '*QwenPaw*' } | Select-Object Id, MainWindowTitle | Format-List
