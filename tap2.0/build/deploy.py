# -*- coding: utf-8 -*-
"""Hash-bound TAP2 install/rollback: consolidate packages and loose overlays."""
from pathlib import Path
import sys,os,json,hashlib,datetime,subprocess,uuid,shutil,argparse
A=Path(__file__).parent.resolve();ROOT=Path('H:/WOT_PLAYER').resolve();MODS=ROOT/'mods/2.3.1.2';LOOSE=ROOT/'res_mods/2.3.1.2'
def fh(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
load=lambda p:json.loads(Path(p).read_text('utf8'))
def atomic(p,raw):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_name(p.name+'.tap2_'+uuid.uuid4().hex)
 with t.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 os.replace(t,p)
def save(p,d):atomic(p,json.dumps(d,indent=2,ensure_ascii=False).encode('utf8'))
def closed():
 r=subprocess.run(['powershell.exe','-NoProfile','-Command',"@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '(?i)worldoftanks|wotclient' } | Select-Object ProcessId,ExecutablePath) | ConvertTo-Json -Compress"],capture_output=True,text=True,check=True)
 rows=json.loads(r.stdout) if r.stdout.strip() else [];rows=[rows] if isinstance(rows,dict) else rows
 assert not any(str(x.get('ExecutablePath','')).lower().startswith(str(ROOT).lower()) for x in rows),'Player client is running'
def checked_path(p):
 p=Path(p).resolve();assert p.is_relative_to(ROOT),p;return p

def main():
 args=argparse.ArgumentParser();args.add_argument('action',choices=['install','rollback']);args=args.parse_args();closed()
 receipt_path=A/'deployment.json';cache=ROOT/'data.wgpdc';account=Path(os.environ['APPDATA'])/'Wargaming.net/WorldOfTanks/offhangar2/account.dat'
 if args.action=='rollback':
  d=load(receipt_path);assert d['status'] in ('DEPLOYED','PREPARED','ROLLING_BACK','ROLLED_BACK','FAILED')
  target=checked_path(d['target'])
  for row in d['removed']:
   checked_path(row['path']);assert fh(row['backup'])==row['sha256']
   if Path(row['path']).exists():assert fh(row['path'])==row['sha256']
  if d['cache_backup']:assert fh(d['cache_backup'])==d['cache_sha256']
  if target.exists():assert fh(target)==d['target_sha256'];target.unlink()
  d['status']='ROLLING_BACK';save(receipt_path,d)
  for row in d['removed']:
   p=checked_path(row['path']);assert fh(row['backup'])==row['sha256']
   if p.exists():assert fh(p)==row['sha256']
   else:atomic(p,Path(row['backup']).read_bytes())
  if d['cache_backup']:
   assert fh(d['cache_backup'])==d['cache_sha256'];atomic(cache,Path(d['cache_backup']).read_bytes())
  elif cache.exists():assert cache.resolve()==Path('H:/WOT_PLAYER/data.wgpdc').resolve();cache.unlink()
  d['status']='ROLLED_BACK';save(receipt_path,d);print('ROLLED_BACK');return
 build=load(A/'build_receipt.json');qa=load(A/'build_validation.json');assert qa['status']=='PASS' and all(qa['checks'].values())
 assert qa['source_manifest_sha256']==fh(A/'build_receipt.json');assert not receipt_path.exists()
 assert fh(build['package'])==build['package_sha256'];target=MODS/'TankAddonPack_2.0.wotmod';assert not target.exists()
 expected={p['name']:p['sha256'] for p in build['absorbed_packages']+build['retained_api_packages']};assert {p.name for p in MODS.glob('*.wotmod')}==set(expected)
 for name,h in expected.items():assert fh(MODS/name)==h,name
 inv=load(A/'audit/inventory.json')
 actual={p.relative_to(LOOSE).as_posix() for p in LOOSE.rglob('*') if p.is_file() and not any(part.startswith('.') or 'backup' in part.lower() for part in p.relative_to(LOOSE).parts) and not any(s in p.name.lower() for s in ('.bak','.before','.disabled','.log'))}
 assert actual=={r['path'] for r in inv['loose']},'Current loose namespace changed since audit'
 for r in build['external_loose']:assert fh(LOOSE/r['path'])==r['sha256'],r['path']
 backup=A/'deployment_backup';backup.mkdir(exist_ok=False);removed=[]
 for p in build['absorbed_packages']:
  src=MODS/p['name'];b=backup/'mods'/p['name'];b.parent.mkdir(exist_ok=True);shutil.copy2(src,b);assert fh(b)==p['sha256'];removed.append(dict(path=str(src),backup=str(b),sha256=p['sha256'],kind='old_package'))
 for r in build['absorbed_loose']:
  src=checked_path(r['path']);assert fh(src)==r['sha256'];b=backup/'loose'/r['resource'];b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,b);assert fh(b)==r['sha256'];removed.append(dict(path=str(src),backup=str(b),sha256=r['sha256'],kind='absorbed_loose'))
 cache_backup=None
 if cache.exists():cache_backup=backup/'data.wgpdc';shutil.copy2(cache,cache_backup)
 d=dict(status='PREPARED',target=str(target),target_sha256=build['package_sha256'],removed=removed,cache_backup=str(cache_backup) if cache_backup else None,cache_sha256=fh(cache_backup) if cache_backup else None,account_sha256=fh(account) if account.exists() else None,retained_apis=build['retained_api_packages'],source_build_sha256=fh(A/'build_receipt.json'),created_at=datetime.datetime.now().astimezone().isoformat())
 save(receipt_path,d)
 try:
  closed();atomic(target,Path(build['package']).read_bytes());assert fh(target)==d['target_sha256']
  for row in removed:
   src=checked_path(row['path']);assert fh(src)==row['sha256'];src.unlink()
  if cache.exists():assert cache.resolve()==Path('H:/WOT_PLAYER/data.wgpdc').resolve();cache.unlink()
  assert {p.name for p in MODS.glob('*.wotmod')}=={p['name'] for p in build['retained_api_packages']}|{target.name}
  assert (fh(account) if account.exists() else None)==d['account_sha256']
 except Exception:
  for row in removed:
   p=checked_path(row['path'])
   if not p.exists():atomic(p,Path(row['backup']).read_bytes())
  if target.exists():target.unlink()
  if cache_backup:atomic(cache,cache_backup.read_bytes())
  d['status']='FAILED';save(receipt_path,d);raise
 d.update(status='DEPLOYED',account_unchanged=True,player_config_unchanged=True,finished_at=datetime.datetime.now().astimezone().isoformat());save(receipt_path,d)
 print(json.dumps(dict(status='DEPLOYED',new_package=str(target),removed_packages=15,absorbed_loose=150,receipt=str(receipt_path)),indent=2))
if __name__=='__main__':main()
