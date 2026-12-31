# -*- coding: utf-8 -*-
"""TAP2.0 effective-resource union; keeps engine core/config and API identities."""
from pathlib import Path
from contextlib import ExitStack
import sys,zipfile,json,hashlib,xml.etree.ElementTree as ET,re,datetime,shutil
A=Path(__file__).parent.resolve();R=A.parents[1];sys.path.insert(0,str(R));sys.dont_write_bytecode=True
from tank_workshop.vehicles import ClientSources,serialize_xml
from tank_workshop.package_integration import _check_ids
from tank_workshop.delivery import verify_installable_package
ROOT=Path('H:/WOT_PLAYER');LOOSE=ROOT/'res_mods/2.3.1.2'
load=lambda p:json.loads(Path(p).read_text('utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
def fh(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
inv=load(A/'audit/inventory.json');packages=inv['active_packages'];api=[p for p in packages if p['name'].startswith('han_')];absorbed=[p for p in packages if p not in api]
assert len(api)==3 and len(absorbed)==15 and not inv['package_collisions']
assert {p.name for p in (ROOT/'mods/2.3.1.2').glob('*.wotmod')}=={p['name'] for p in packages}
for row in packages:assert fh(ROOT/'mods/2.3.1.2'/row['name'])==row['sha256'],row['name']
core_prefix='scripts/client/gui/mods/offhangar2/'
external_exact={'scripts/client/gui/mods/mod_offhangar2.pyc','scripts/client/gui/mods/mod_w231_delivery.pyc','audioww/audio_mods.xml','readme.txt','gui/unbound/res_map.json'}
api_names=set()
for item in api:
 api_names.update(n[4:] for n in item['members'] if n.startswith('res/'))
loose_rows={r['path']:r for r in inv['loose']}
extra=[];external=[]
for key,row in loose_rows.items():
 if key.startswith(core_prefix) or key in external_exact or key.startswith('scripts/client/gui/mods/Names/') or key.startswith('gui/gameface/_dist/') or key in api_names:
  external.append(row);continue
 if any(t in key.lower() for t in ('_probe.pyc','_check.pyc','__pycache__')):continue
 extra.append(key)
registry=re.compile(r'^scripts/item_defs/vehicles/(?:[^/]+/(?:list\.xml|components/[^/]+\.xml)|common/gun_effects\.xml)$')
owners={};records=[];removed_loose=[];vehicle_names=[]
output=A/'delivery/TankAddonPack_2.0.wotmod';output.parent.mkdir(parents=True,exist_ok=True);assert not output.exists()
with ExitStack() as stack:
 archives={p['name']:stack.enter_context(zipfile.ZipFile(ROOT/'mods/2.3.1.2'/p['name'])) for p in absorbed}
 for row in absorbed:
  z=archives[row['name']]
  for n in row['members']:
   assert n.startswith('res/'),(row['name'],n)
   key=n[4:];assert key.casefold() not in owners,key
   owners[key.casefold()]=dict(key=key,package=row['name'],member=n)
 for key in extra:owners.setdefault(key.casefold(),dict(key=key,package=None,member=None))
 # Existing active package keys may overlap the external OH2 core: capture their
 # effective bytes, but leave the external core resource in place after install.
 with ClientSources(ROOT,'2.3.1.2').batch() as client,zipfile.ZipFile(output,'x',zipfile.ZIP_STORED,allowZip64=False) as out:
  meta=ET.Element('root')
  for k,v in dict(id='tankaddonpack.tap2',version='2.0.0',name='Tank Add-on Pack 2.0',description='TAP 1.7 plus Z10ME, J5, HMS Victory, KV222, ZBD86A and current player vehicle add-ons; effective resources preserved').items():ET.SubElement(meta,k).text=v
  out.writestr('meta.xml',ET.tostring(meta,encoding='utf8',xml_declaration=True))
  for index,item in enumerate(sorted(owners.values(),key=lambda r:r['key'].casefold())):
   key=item['key'];loose=LOOSE/key;source='package:'+str(item['package'])
   if loose.is_file():raw=loose.read_bytes();source='loose:'+key
   else:raw=archives[item['package']].read(item['member'])
   if registry.fullmatch(key) and not key.endswith('/common/gun_effects.xml'):
    tree=client.xml(key,True);_check_ids(tree,'res/'+key);raw=serialize_xml(tree);source+=';effective_registry_union'
   if key.endswith('.pyc'):assert raw[:4]==b'\x03\xf3\x0d\x0a',key
   assert not any(t in key.lower() for t in ('_probe.pyc','_check.pyc')),key
   out.writestr('res/'+key,raw)
   record=dict(resource=key,sha256=sha(raw),bytes=len(raw),source=source)
   if registry.fullmatch(key):record['registry']=True
   if re.fullmatch(r'scripts/item_defs/vehicles/[^/]+/[^/]+\.xml',key) and not key.endswith('/list.xml'):vehicle_names.append(key)
   records.append(record)
   if loose.is_file() and not key.startswith(core_prefix) and key not in external_exact and not key.startswith('scripts/client/gui/mods/Names/') and key not in api_names:
    removed_loose.append(dict(resource=key,path=str(loose),sha256=fh(loose),bytes=loose.stat().st_size))
   if index%4000==0:print('PACKED',index,'/',len(owners),flush=True)
validation=verify_installable_package(output)
# No active package path may conflict with retained API packages.
assert not any('res/'+r['resource'] in item['members'] for r in records for item in api)
for p in api:
 target=A/'delivery/dependencies'/p['name'];target.parent.mkdir(exist_ok=True);shutil.copy2(ROOT/'mods/2.3.1.2'/p['name'],target);assert fh(target)==p['sha256']
record=dict(status='BUILT',created_at=datetime.datetime.now().astimezone().isoformat(),package=str(output),package_sha256=fh(output),package_validation=validation,absorbed_packages=absorbed,retained_api_packages=api,resources=records,absorbed_loose=removed_loose,external_loose=external,vehicle_definitions=vehicle_names,counts=dict(absorbed_packages=len(absorbed),retained_apis=len(api),resources=len(records),absorbed_loose=len(removed_loose),external_loose=len(external),vehicle_definitions=len(vehicle_names)),config_sha256=fh(LOOSE/'scripts/client/gui/mods/offhangar2/config.json'),audio_mods_sha256=fh(LOOSE/'audioww/audio_mods.xml'))
(A/'build_receipt.json').write_text(json.dumps(record,indent=2,ensure_ascii=False),encoding='utf8');print(json.dumps(record['counts'],indent=2),flush=True)
