' SSH with expect-like interaction using VBScript
Dim WshShell, oExec, strOutput
Set WshShell = CreateObject("WScript.Shell")

' Launch SSH
Set oExec = WshShell.Exec("ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL admin@10.0.0.159")

' Wait for password prompt
WScript.Sleep 3000

' Send password
oExec.StdIn.WriteLine "ruan780429"
WScript.Sleep 2000

' Now run commands as admin (no sudo needed for first commands)
oExec.StdIn.WriteLine "sudo -S iptables -t nat -L PREROUTING -n --line-numbers"
WScript.Sleep 1000
oExec.StdIn.WriteLine "Aa147258"
WScript.Sleep 2000

' Collect output from stdout
strOutput = ""
On Error Resume Next
Do While Not oExec.StdOut.AtEndOfStream
    strOutput = strOutput & oExec.StdOut.ReadLine() & vbCrLf
    If Len(strOutput) > 10000 Then Exit Do
Loop
On Error Goto 0

' Also get stderr
Dim strErr
strErr = ""
On Error Resume Next
Do While Not oExec.StdErr.AtEndOfStream
    strErr = strErr & oExec.StdErr.ReadLine() & vbCrLf
    If Len(strErr) > 5000 Then Exit Do
Loop
On Error Goto 0

WScript.Echo "=== STDOUT ==="
WScript.Echo strOutput
WScript.Echo "=== STDERR ==="
WScript.Echo strErr

' Clean up
oExec.Terminate
Set oExec = Nothing
Set WshShell = Nothing
