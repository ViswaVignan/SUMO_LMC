import subprocess
import json

out = subprocess.check_output(['powershell', '-Command', 'Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 20 -Property ProcessName, Id, WorkingSet64 | ConvertTo-Json'])
procs = json.loads(out)
for p in procs:
    print(f"{p['ProcessName']} (PID {p['Id']}): {p['WorkingSet64']/(1024*1024):.1f} MB")

