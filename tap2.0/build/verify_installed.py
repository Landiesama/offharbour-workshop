# -*- coding: utf-8 -*-
from pathlib import Path
import zipfile,json,hashlib,sys,datetime,os
A=Path(__file__).parent.resolve();R=A.parents[1];sys.path.insert(0,str(R))
from tank_workshop.vehicles import ClientSources
from tank_workshop.native import parse_xml
from tank_workshop.package_integration import _signature
load=lambda p:json.loads(Path(p).read_text('utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
b=load(A/'build_receipt.json');d=load(A/'deployment.json');assert d['status']=='DEPLOYED'
account=Path(os.environ['APPDATA'])/'Wargaming.net/WorldOfTanks/offhangar2/account.dat';assert (sha(account.read_bytes()) if account.exists() else None)==d['account_sha256']
checks={};count=0
with ClientSources('H:/WOT_PLAYER','2.3.1.2').batch() as c:
 for row in b['resources']:
  raw,origin=c.read(row['resource']);assert sha(raw)==row['sha256'],(row['resource'],origin);count+=1
 for row in b['external_loose']:
  p=Path('H:/WOT_PLAYER/res_mods/2.3.1.2')/row['path']
  raw=p.read_bytes() if p.exists() else c.read(row['path'])[0]
  assert sha(raw)==row['sha256'],row['path']
 cfg=json.loads(c.read('scripts/client/gui/mods/offhangar2/config.json')[0]);assert cfg['RB7_ARENA_BOUNDARY_WALLS'] is False and cfg['RB7_FULL_DISTANCE_PHYSICS'] is True
 assert parse_xml(c.read('scripts/item_defs/vehicles/common/gun_effects.xml')[0],item_defs=True).find('shot_TW_ad85ee721cfd') is not None
checks.update(all18926_resources_effective_exact=True,all_external_player_files_unchanged=True,account_hash_unchanged=True,victory_gun_effect_present=True,boundary_and_water_flags=True)
for item in b['retained_api_packages']:assert sha((Path('H:/WOT_PLAYER/mods/2.3.1.2')/item['name']).read_bytes())==item['sha256']
checks['all3_api_packages_retained_exact']=True
result=dict(status='PASS',verified_at=datetime.datetime.now().astimezone().isoformat(),checks=checks,effective_resources=count,build_sha256=sha((A/'build_receipt.json').read_bytes()),deployment_sha256=sha((A/'deployment.json').read_bytes()))
(A/'installed_verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
