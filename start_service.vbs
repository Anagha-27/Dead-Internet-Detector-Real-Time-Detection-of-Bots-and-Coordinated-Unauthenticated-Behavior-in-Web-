' Dead Internet Detector - Silent Background Service Launcher with Startup Debug Logging
On Error Resume Next

Dim objFSO, objShell, strUserHome, strLogPath1, strLogPath2
Set objFSO = CreateObject("Scripting.FileSystemObject")
Set objShell = CreateObject("WScript.Shell")

' 1. Log paths (User Profile Home outside OneDrive + Local data folder)
strUserHome = objShell.ExpandEnvironmentStrings("%USERPROFILE%")
strLogPath1 = strUserHome & "\startup_debug.log"

Dim strScriptPath, strProjectDir, strPython, strPythonW, strServiceScript
strScriptPath = WScript.ScriptFullName
strProjectDir = objFSO.GetParentFolderName(strScriptPath)
strPython = strProjectDir & "\backend\.venv\Scripts\python.exe"
strPythonW = strProjectDir & "\backend\.venv\Scripts\pythonw.exe"
strServiceScript = strProjectDir & "\backend\run_service.py"
strLogPath2 = strProjectDir & "\backend\data\startup_debug.log"

Sub LogMsg(msg)
    Dim f
    On Error Resume Next
    ' Log to User Home (C:\Users\<User>\startup_debug.log)
    Set f = objFSO.OpenTextFile(strLogPath1, 8, True)
    If Err.Number = 0 Then
        f.WriteLine Now & " | " & msg
        f.Close
    End If
    Err.Clear
    ' Log to Project Directory
    Set f = objFSO.OpenTextFile(strLogPath2, 8, True)
    If Err.Number = 0 Then
        f.WriteLine Now & " | " & msg
        f.Close
    End If
    Err.Clear
End Sub

LogMsg "=========================================================="
LogMsg "[START] start_service.vbs invoked by Windows Startup"
LogMsg "Project Directory : " & strProjectDir
LogMsg "PythonW Binary    : " & strPythonW
LogMsg "Service Script    : " & strServiceScript

' 2. Retry loop (up to 30 seconds) to wait for OneDrive virtual drive mounting on boot
Dim retries, ready
ready = False
For retries = 1 To 30
    If (objFSO.FileExists(strPython) Or objFSO.FileExists(strPythonW)) And objFSO.FileExists(strServiceScript) Then
        ready = True
        If retries > 1 Then
            LogMsg "OneDrive files mounted and ready after " & retries & " seconds."
        Else
            LogMsg "OneDrive files are immediately accessible."
        End If
        Exit For
    Else
        LogMsg "Waiting for OneDrive files to mount (Attempt " & retries & "/30)..."
        WScript.Sleep 1000
    End If
Next

If Not ready Then
    LogMsg "[ERROR] Required files not found after 30s. python=" & objFSO.FileExists(strPython) & ", script=" & objFSO.FileExists(strServiceScript)
    WScript.Quit 1
End If

' 3. Set Working Directory to backend
objShell.CurrentDirectory = strProjectDir & "\backend"
LogMsg "Working Directory set to: " & objShell.CurrentDirectory

' 4. Spawn Python in background with window style 0 (Hidden)
Dim strExeToUse, strCommand, errNum
If objFSO.FileExists(strPython) Then
    strExeToUse = strPython
Else
    strExeToUse = strPythonW
End If
strCommand = """" & strExeToUse & """ """ & strServiceScript & """"
LogMsg "[SPAWN] Executing: " & strCommand

Err.Clear
objShell.Run strCommand, 0, False
errNum = Err.Number

If errNum = 0 Then
    LogMsg "[SUCCESS] Python background daemon spawned successfully with window style 0 (hidden)."
Else
    LogMsg "[ERROR] objShell.Run failed with Error #" & errNum & ": " & Err.Description
End If
LogMsg "=========================================================="
