Option Explicit
Dim shell, fso, projectDir, running, svc, processes, proc, cmdLine
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
projectDir = fso.GetParentFolderName(WScript.ScriptFullName)
running = False
On Error Resume Next
Set svc = GetObject("winmgmts:\\.\root\cimv2")
Set processes = svc.ExecQuery("SELECT Name, CommandLine FROM Win32_Process WHERE Name='pythonw.exe' OR Name='python.exe'")
For Each proc In processes
    cmdLine = ""
    If Not IsNull(proc.CommandLine) Then cmdLine = LCase(CStr(proc.CommandLine))
    If InStr(cmdLine, "ticketera.py") > 0 Then running = True
Next
Err.Clear
On Error GoTo 0
If Not running Then
    If fso.FileExists(projectDir & "\iniciar_ticketera.bat") Then
        shell.Run "cmd.exe /c " & Chr(34) & projectDir & "\iniciar_ticketera.bat" & Chr(34), 0, False
    End If
End If
shell.Run "https://buffetclubsm.com.ar/salon/", 1, False
