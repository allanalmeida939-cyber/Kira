' 2026-12-18: abre o "Kira WPF.bat" sem nenhuma janela de console (a telinha de abertura e a WPF aparecem sozinhas).
' Uso: wscript kira_hidden.vbs "caminho\Kira WPF.bat" [--autostart]
Set sh = CreateObject("WScript.Shell")
Set env = sh.Environment("PROCESS")
env("KIRA_HIDDEN") = "1"
args = ""
For i = 1 To WScript.Arguments.Count - 1
  args = args & " " & WScript.Arguments(i)
Next
sh.Run "cmd /c """"" & WScript.Arguments(0) & """" & args & """", 0, False
