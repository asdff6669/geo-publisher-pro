@echo off
netstat -ano | findstr /C:":8001 " | findstr LISTENING
if errorlevel 1 (
  echo %date% %time% port 8001 down, restarting >> "E:\Geo发布系统\geo-publisher-pro\watchdog.log"
  start "" wscript.exe "E:\Geo发布系统\geo-publisher-pro\startup.vbs"
)
