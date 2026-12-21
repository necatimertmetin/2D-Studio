Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
shell.CurrentDirectory = root
python = root & "\.launcher-venv\Scripts\pythonw.exe"
If Not fso.FileExists(python) Then
  MsgBox "Run launcher\install-windows.bat first.", 48, "2D Studio"
  WScript.Quit 1
End If
shell.Run Chr(34) & python & Chr(34) & " " & Chr(34) & root & "\launcher\main.py" & Chr(34), 0, False
