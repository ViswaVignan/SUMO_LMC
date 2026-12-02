import subprocess
import json

out = subprocess.check_output(['powershell', '-Command', 'Get-CimInstance Win32_Process -Filter "ProcessId = 9848 or ProcessId = 26544" | Select-Object ProcessId, CommandLine | ConvertTo-Json'])
print(out.decode())

