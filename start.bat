@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "E:\Geo发布系统\geo-publisher-pro"
"C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe" app.py
