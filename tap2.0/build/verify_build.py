from pathlib import Path
import sys,json,hashlib,zipfile,datetime,xml.etree.ElementTree as ET
A=Path(__file__).parent.resolve();R=A.parents[1];sys.path.insert(0,str(R));sys.dont_write_bytecode=True
from tank_workshop.vehicles import ClientSources
from tank_workshop.native import parse_xml
from tank_workshop.package_integration import _signature,_check_ids
load=lambda p:json.loads(Path(p).read_text('utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
d=load(A/'build_receipt.json');checks={};counts={'byte_identical':0,'registry_semantically_identical':0};added=[]
with zipfile.ZipFile(d['package']) as z,ClientSources('H:/WOT_PLAYER','2.3.1.2').batch() as client:
 assert z.testzip() is None
 for index,row in enumerate(d['resources']):
  key=row['resource'];raw=z.read('res/'+key);assert sha(raw)==row['sha256'],key
  if row.get('registry') and not key.endswith('/common/gun_effects.xml'):
   actual=parse_xml(raw,item_defs=True);expected=client.xml(key,True);assert _signature(actual)==_signature(expected),key;_check_ids(actual,'res/'+key);counts['registry_semantically_identical']+=1
   if key.endswith('/list.xml'):
    layers=client.layers(key);base=parse_xml(layers[-1][0],item_defs=True);base_names={n.tag for n in base}
    for n in actual:
     if n.tag not in base_names and n.find('id') is not None:added.append(dict(nation=key.split('/')[3],vehicle=n.tag,id=n.findtext('id'),tags=n.findtext('tags'),userString=n.findtext('userString')))
  else:
   before,origin=client.read(key);assert sha(before)==row['sha256'],(key,origin);counts['byte_identical']+=1
  if index%6000==0:print('VERIFY',index,flush=True)
 members={n.casefold() for n in z.namelist() if n.startswith('res/')}
 for api in d['retained_api_packages']:assert not members&{n.casefold() for n in api['members']}
 for effect in ('shot_TW_ad85ee721cfd',):assert parse_xml(z.read('res/scripts/item_defs/vehicles/common/gun_effects.xml'),item_defs=True).find(effect) is not None
 profile=json.loads(z.read('res/tank_workshop/victory/HMS_Victory.json'));assert profile['muzzle_effect']=='shot_TW_ad85ee721cfd'
 for bank in ('tw_victory_salvo023.bnk','tw_victory_salvo024.bnk','tw_victory_distant024.bnk','j5_jet.bnk','z10_hunter_ground.bnk'):assert 'res/audioww/'+bank in z.namelist()
 cfg=json.loads((Path('H:/WOT_PLAYER/res_mods/2.3.1.2/scripts/client/gui/mods/offhangar2/config.json')).read_text('utf8'));assert cfg['RB7_ARENA_BOUNDARY_WALLS'] is False and cfg['RB7_FULL_DISTANCE_PHYSICS'] is True
 for needle in ('Ch_ZBD86A','Ch_Z10ME','Ch_J5Ground','HMS_Victory','KV222'):
  assert any('/'+needle+'.xml' in name for name in z.namelist()),needle
checks.update(all_archive_crc_valid=True,all_source_effective_resources_preserved=True,all_registry_records_and_ids_preserved=True,retained_api_packages_no_overlap=True,victory_private_gun_effect_present=True,all5_required_audio_banks_present=True,boundary_water_configuration_preserved=True,all5_named_new_vehicles_present=True)
result=dict(status='PASS',verified_at=datetime.datetime.now().astimezone().isoformat(),checks=checks,counts=counts,source_manifest_sha256=sha((A/'build_receipt.json').read_bytes()),additional_registry_vehicles=added,additional_registry_count=len(added),vehicle_definitions=d['vehicle_definitions'])
(A/'build_validation.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8');print(json.dumps({k:v for k,v in result.items() if k not in ('additional_registry_vehicles','vehicle_definitions')},indent=2));print('ADDED',len(added),[r['vehicle'] for r in added])
