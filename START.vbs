Option Explicit
Dim sh, fs, folder, script, result, q
Set sh = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
folder = fs.GetParentFolderName(WScript.ScriptFullName)
script = fs.BuildPath(folder, "START_GUI.pyw")
q = Chr(34)
sh.CurrentDirectory = folder
On Error Resume Next
result = -1
result = sh.Run("py -3 -c " & q & "import tkinter; assert __import__('sys').version_info >= (3,10)" & q, 0, True)
If Err.Number = 0 And result = 0 Then
    sh.Run "py -3 " & q & script & q, 0, False
    WScript.Quit
End If
Err.Clear
result = -1
result = sh.Run("python -c " & q & "import tkinter; assert __import__('sys').version_info >= (3,10)" & q, 0, True)
If Err.Number = 0 And result = 0 Then
    sh.Run "python " & q & script & q, 0, False
    WScript.Quit
End If
MsgBox "Install Python 3.10+ from python.org with Tcl/Tk, pip and the Python launcher. Then run START.vbs again.", 48, "Last.fm Music Ranker"
