# -*- coding: utf-8 -*-
"""Build and verify the TAP 2.0 Discord multi-volume release (95 MB max per volume)."""
from pathlib import Path
import json,hashlib,shutil,subprocess,datetime,sys,zipfile
A=Path(__file__).parent.resolve();DELIVERY=A/'delivery';DISCORD=A/'discord';STAGE=A/'_discord_staging';VERIFY=A/'_discord_verify'
BZ=Path('C:/Program Files/Bandizip/bz.exe');VOLUME=95000000
FULL=DELIVERY/'TAP_2.0_完整安装包_2.3.1.2.zip'
EXPECTED_FULL_SHA='86c050dc9f49d3dd60b84185d036cbc09c9c7dd83380f9b592905f3a2c2df275'
DOCS=['安装说明.md','更新日志_Changelog.md','载具与整合清单.md','Discord特供版说明_ZH_EN.md']
ARCHIVE_BASE=DISCORD/'TAP_2.0_会师三军_Discord特供版.7z'
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
assert BZ.is_file() and FULL.is_file()
assert sha(FULL)==EXPECTED_FULL_SHA,(sha(FULL),EXPECTED_FULL_SHA)
assert not DISCORD.exists() and not STAGE.exists() and not VERIFY.exists(),'Discord build output already exists'
DISCORD.mkdir()
STAGE.mkdir()
shutil.copy2(FULL,STAGE/FULL.name)
for name in DOCS:shutil.copy2(DELIVERY/name,STAGE/name)
files=[FULL.name]+DOCS
print('ARCHIVING',len(files),'files; full zip bytes',FULL.stat().st_size,flush=True)
cmd=[str(BZ),'c','-fmt:7z','-l:5','-v:'+str(VOLUME),'-y',str(ARCHIVE_BASE)]+files
run=subprocess.run(cmd,cwd=str(STAGE),capture_output=True)
print('BANDIZIP_EXIT',run.returncode,flush=True)
if run.returncode!=0:
 print(run.stdout.decode('utf8','replace'));print(run.stderr.decode('utf8','replace'));raise SystemExit(run.returncode)
volumes=sorted(DISCORD.glob(ARCHIVE_BASE.name+'.*'))
assert volumes and volumes[0].name.endswith('.001')
assert all(v.stat().st_size>0 and v.stat().st_size<=VOLUME for v in volumes),[ (v.name,v.stat().st_size) for v in volumes ]
assert [v.name.rsplit('.',1)[-1] for v in volumes]==['%03d'%(i+1) for i in range(len(volumes))]
print('VOLUMES',[(v.name,v.stat().st_size) for v in volumes],flush=True)
# Test the multi-volume archive and extract it independently.
run=subprocess.run([str(BZ),'t','-y',str(volumes[0])],capture_output=True)
assert run.returncode==0,run.stdout.decode('utf8','replace')+run.stderr.decode('utf8','replace')
VERIFY.mkdir();run=subprocess.run([str(BZ),'x','-o:'+str(VERIFY),'-y',str(volumes[0])],capture_output=True)
assert run.returncode==0,run.stdout.decode('utf8','replace')+run.stderr.decode('utf8','replace')
assert sha(VERIFY/FULL.name)==EXPECTED_FULL_SHA
for name in DOCS:assert sha(VERIFY/name)==sha(DELIVERY/name),name
rows=[dict(name=v.name,bytes=v.stat().st_size,sha256=sha(v)) for v in volumes]
# Checksum file for all volume files; full-ZIP hash is a comment because that file is inside the archive.
lines=['# TAP 2.0 会师三军 / Three Services United - Discord split volumes','# Extracted full installation ZIP SHA256: '+EXPECTED_FULL_SHA,'']+[r['sha256']+'  '+r['name'] for r in rows]
(DISCORD/'SHA256SUMS_Discord.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
shutil.copy2(DELIVERY/'Discord特供版说明_ZH_EN.md',DISCORD/'Discord特供版说明_ZH_EN.md')
record=dict(status='PASS',release='TAP 2.0 会师三军 / Three Services United - Discord Edition',built_at=datetime.datetime.now().astimezone().isoformat(),format='7z multi-volume',max_volume_decimal_bytes=100000000,target_volume_bytes=VOLUME,volume_count=len(rows),total_volume_bytes=sum(r['bytes'] for r in rows),volumes=rows,full_install_zip=dict(name=FULL.name,bytes=FULL.stat().st_size,sha256=EXPECTED_FULL_SHA),docs={name:sha(DELIVERY/name) for name in DOCS},archive_test_pass=True,extraction_and_hashes_pass=True,account_or_save_data_included=False,source_docs_updated=True)
(A/'discord_release.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
# Remove only the build/verification staging directories after verifying their resolved paths.
for p in (STAGE,VERIFY):
 resolved=p.resolve();assert resolved.is_relative_to(A.resolve()) and resolved.name in ('_discord_staging','_discord_verify');shutil.rmtree(resolved)
print(json.dumps(record,ensure_ascii=False,indent=2))
