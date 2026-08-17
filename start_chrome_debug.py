import subprocess
import time
import os

# Start Chrome with remote debugging and system proxy
chrome_path = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"
debug_port = 9222
user_data_dir = os.path.expanduser("~") + "\\AppData\\Local\\Google\\Chrome\\User Data"

# Get PAC URL
import winreg
key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\\Internet Settings")
pac_url = winreg.QueryValueEx(key, "AutoConfigURL")[0]
winreg.CloseKey(key)

cmd = [
    chrome_path,
    f"--remote-debugging-port={debug_port}",
    f"--user-data-dir={user_data_dir}",
    f"--proxy-pac-url={pac_url}",
    "--no-first-run",
    "--no-default-browser-check",
    "https://www.reddit.com"
]

print("Starting Chrome with remote debugging...")
print(f"PAC URL: {pac_url}")

proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
print(f"Chrome started with PID: {proc.pid}")
print("Waiting 10 seconds for Chrome to initialize...")
time.sleep(10)

# Test connection
import urllib.request
try:
    resp = urllib.request.urlopen(f"http://127.0.0.1:{debug_port}/json/version", timeout=5)
    version = resp.read().decode()
    print(f"Chrome DevTools version: {version[:100]}")
except Exception as e:
    print(f"Cannot connect to Chrome DevTools: {e}")

print("\nChrome is ready for Playwright connection!")
