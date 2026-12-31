# -*- coding: utf-8 -*-
from pathlib import Path
import json,datetime,subprocess,time,re
A=Path(__file__).parent;G=Path('H:/WOT_PLAYER');start=datetime.datetime.now().astimezone();threshold=start.strftime('%Y-%m-%d %H:%M:%S')
assert not subprocess.check_output(['tasklist','/FI','IMAGENAME eq WorldOfTanks.exe','/FO','CSV','/NH']).decode('mbcs','ignore').lower().count('worldoftanks.exe')
p=subprocess.Popen([str(G/'win64/WorldOfTanks.exe')],cwd=str(G),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def lines():
 text=(G/'python.log').read_bytes().decode('utf8','replace');return [s for s in text.splitlines() if re.match(r'^\d{4}-',s) and s[:19]>=threshold]
result=dict(status='WAITING',started_at=start.isoformat(),pid=p.pid)
end=time.monotonic()+210
while time.monotonic()<end:
 rows=lines();ready=[s for s in rows if 'HANGAR LOADING STATE: HANGAR READY' in s]
 if ready:result.update(status='PASS',ready=ready);break
 if p.poll() is not None:result.update(status='CLIENT_EXITED',exit_code=p.poll());break
 time.sleep(.5)
else:result['status']='TIMEOUT'
rows=lines();result['package_conflicts']=[s for s in rows if 'conflicting with' in s or 'ignored due to conflict' in s];result['descriptor_failures']=[s for s in rows if 'cannot rebuild descriptor' in s or 'KeyError: 21014' in s]
result['tap_package_loaded']=[s for s in rows if 'tankaddonpack_2.0.wotmod' in s.lower() and 'loaded' in s.lower()]
result['module_error_lines']=[s for s in rows if ('[ERROR]' in s or 'Traceback' in s) and ('TankAddonPack' in s or 'ImportError' in s)]
result['physics_install']=[s for s in rows if '"full_distance_physics":true' in s and '"event":"INSTALLED"' in s]
if result['status']=='PASS' and (result['package_conflicts'] or result['descriptor_failures'] or not result['tap_package_loaded']):result['status']='RESOURCE_CHECK_FAILED'
result['finished_at']=datetime.datetime.now().astimezone().isoformat();(A/'native_startup_receipt.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2));assert result['status']=='PASS'
