' SSH with password via Windows Script Host
' Implements expect-like interaction
Dim WshShell, oExec, strCmd, strPassword
strPassword = "ruan780429"

Set WshShell = CreateObject("WScript.Shell")

' Open an SSH session
strCmd = "ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL admin@10.0.0.159"

Set oExec = WshShell.Exec(strCmd)

' Wait for password prompt
WScript.Sleep 2000

' Send password
oExec.StdIn.WriteLine strPassword

WScript.Sleep 1000

' Run commands
oExec.StdIn.WriteLine "sudo -S iptables -t nat -L PREROUTING -n --line-numbers"
WScript.Sleep 1000
oExec.StdIn.WriteLine "Aa147258" ' sudo password
WScript.Sleep 2000

' Read output
Dim strOutput
strOutput = ""
Do While Not oExec.StdOut.AtEndOfStream
    strOutput = strOutput & oExec.StdOut.ReadLine() & vbCrLf
    If Len(strOutput) > 5000 Then Exit Do
Loop
strOutput = strOutput & "---STDERR---" & vbCrLf
Do While Not oExec.StdErr.AtEndOfStream
    strOutput = strOutput & oExec.StdErr.ReadLine() & vbCrLf
    If Len(strOutput) > 5000 Then Exit Do
Loop

WScript.Echo strOutput

' Clean up
oExec.Terminate
Set oExec = Nothing
Set WshShell = Nothing
