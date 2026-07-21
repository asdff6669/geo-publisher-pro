Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "cmd /c cd /d E:\Geo发布系统\geo-publisher-pro && python app.py", 0, False
