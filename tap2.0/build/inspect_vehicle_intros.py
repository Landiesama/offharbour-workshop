from pathlib import Path
import zipfile,json,xml.etree.ElementTree as ET,re
A=Path(__file__).parent;p=A/'delivery/TankAddonPack_2.0.wotmod'
wanted=('Ch_Z10ME','Ch_J5Ground','HMS_Victory','Ch_ZBD86A','KV222')
with zipfile.ZipFile(p) as z:
 names=z.namelist()
 for v in wanted:
  files=[n for n in names if re.search(r'(?i)(^|/)\\?'+re.escape(v)+r'(\.xml|\.json|\\.xml)?$',n)]
  desc=[n for n in names if n.endswith('/'+v+'.xml')]
  print('\n===',v,desc)
  for n in desc:
   root=ET.fromstring(z.read(n));print('name',root.tag,'id',root.findtext('id'),'userString',root.findtext('userString'),'level',root.findtext('level'),'tags',root.findtext('tags'))
   for tag in ('speedLimits','script','hull','chassis','turrets','guns','health','armor','isWheeled','isTracked','vehicleSize','enginePower'):
    e=root.find(tag)
    if e is not None:print(tag,ET.tostring(e,encoding='unicode')[:1400])
  for n in names:
   if v in n and n.lower().endswith('.json') and len(n)<200:
    raw=z.read(n)
    if len(raw)<2000000:
     try:d=json.loads(raw)
     except Exception:continue
     print('JSON',n,type(d).__name__,list(d)[:20] if isinstance(d,dict) else len(d))
     if v in ('HMS_Victory','Ch_Z10ME','Ch_J5Ground'):
      keep={}
      for k in ('health','maxHealth','speedLimit','speedLimits','tier','type','name','userString','description','muzzle_effect','muzzleEffect','guns','chassis','hull','vehicleType','vehicleSize','physics','seats','enginePower','mass','hitPoints','armor','id','vehicle'):
       if k in d:keep[k]=d[k]
      print(json.dumps(keep,ensure_ascii=False)[:2800])
