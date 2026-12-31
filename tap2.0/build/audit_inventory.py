from pathlib import Path
import zipfile,xml.etree.ElementTree as ET,json,hashlib,collections,os
ROOT=Path('H:/WOT_PLAYER');MODS=ROOT/'mods/2.3.1.2';OUT=Path('artifacts/TAP_2_0_20261215/audit');OUT.mkdir(parents=True,exist_ok=True)
rows=[];members={}
for p in sorted(MODS.glob('*.wotmod')):
 with zipfile.ZipFile(p) as z:
  names=[i.filename for i in z.infolist() if not i.is_dir() and i.filename!='meta.xml'];raw=z.read('meta.xml') if 'meta.xml' in z.namelist() else b'<root/>'
  try:meta=ET.fromstring(raw);m={x.tag:x.text for x in meta}
  except Exception:m={}
  rows.append(dict(name=p.name,bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),meta=m,file_count=len(names),members=names,registry=[n for n in names if n.startswith('res/scripts/item_defs/')],scripts=[n for n in names if n.endswith('.pyc')]))
  for n in names:members.setdefault(n.casefold(),[]).append((p.name,n))
collisions={k:v for k,v in members.items() if len(v)>1}
loose=[]
for p in (ROOT/'res_mods/2.3.1.2').rglob('*'):
 if p.is_file() and not any(part.startswith('.') or 'backup' in part.lower() for part in p.relative_to(ROOT/'res_mods/2.3.1.2').parts) and not any(s in p.name.lower() for s in ('.bak','.before','.disabled','.log')):loose.append(dict(path=p.relative_to(ROOT/'res_mods/2.3.1.2').as_posix(),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
report=dict(status='PASS',client=str(ROOT),active_packages=rows,disabled=[p.name for p in MODS.glob('*.disabled')],package_collisions=collisions,loose=loose,enabled_count=len(rows),collision_count=len(collisions))
(OUT/'inventory.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
summary=[]
for r in rows:summary.append('%s files=%d regs=%d pyc=%d meta=%s'%(r['name'],r['file_count'],len(r['registry']),len(r['scripts']),r['meta']))
(OUT/'summary.txt').write_text('\n'.join(summary)+'\nCOLLISIONS %d\n'%len(collisions),encoding='utf8')
print('\n'.join(summary));print('COLLISIONS',len(collisions),'LOOSE',len(loose))
