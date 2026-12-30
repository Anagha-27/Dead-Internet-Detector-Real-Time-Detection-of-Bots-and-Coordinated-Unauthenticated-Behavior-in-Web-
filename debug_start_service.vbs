' Dead Internet Detector - DEBUG Launcher via Startup (captures stdout+stderr)
' Calls debug_capture.bat which redirects all Python output to service_output.log
' Place this in the Windows Startup folder to capture the exact failure reason.
On Error Resume Next

Dim objFSO, objShell, strProjectDir, strBatPath

Set objFSO = CreateObject("Scripting.FileSystemObject")
Set objShell = CreateObject("WScript.Shell")

strProjectDir = objFSO.GetParentFolderName(WScript.ScriptFullName)
strBatPath    = strProjectDir & "\debug_capture.bat"

' Set working directory
objShell.CurrentDirectory = strProjectDir & "\backend"

' Log startup invocation to user home (outside OneDrive, always writable at boot)
Dim strLogPath, fLog
strLogPath = objShell.ExpandEnvironmentStrings("%USERPROFILE%") & "\startup_debug.log"
Set fLog = objFSO.OpenTextFile(strLogPath, 8, True)
fLog.WriteLine "=========================================="
fLog.WriteLine Now & " | [DEBUG VBS] Invoked via Startup"
fLog.WriteLine Now & " | Calling: " & strBatPath
fLog.Close

Dim errNum
Err.Clear
' Run cmd /c debug_capture.bat with a visible console window so we can also see it briefly
' Wait=False (async) — bat runs in background, writes log, and exits when Python exits
objShell.Run "cmd /c """ & strBatPath & """", 1, False
errNum = Err.Number

Set fLog = objFSO.OpenTextFile(strLogPath, 8, True)
If errNum = 0 Then
    fLog.WriteLine Now & " | [DEBUG VBS] cmd launched successfully (Err=0)"
Else
    fLog.WriteLine Now & " | [DEBUG VBS] cmd launch FAILED Error #" & errNum & ": " & Err.Description
End If
fLog.Close
