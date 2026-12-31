# -*- coding: utf-8 -*-
"""Build the TAP 2.0 Discord 20 MB edition: every part <= 19,000,000 bytes."""
from pathlib import Path
import json,hashlib,shutil,subprocess,datetime
A=Path(__file__).parent.resolve();DELIVERY=A/'delivery';OUT=A/'discord_20mb';STAGE=A/'_discord20_staging';VERIFY=A/'_discord20_verify'
BZ=Path('C:/Program Files/Bandizip/bz.exe');VOLUME=19000000
FULL=DELIVERY/'TAP_2.0_完整安装包_2.3.1.2.zip';EXPECTED='86c050dc9f49d3dd60b84185d036cbc09c9c7dd83380f9b592905f3a2c2df275'
DOCS=['安装说明.md','更新日志_Changelog.md','载具与整合清单.md','Discord20MB特供版说明_ZH_EN.md'];BASE=OUT/'TAP_2.0_会师三军_Discord20MB特供版.7z'
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
assert BZ.is_file() and FULL.is_file() and sha(FULL)==EXPECTED
assert not OUT.exists() and not STAGE.exists() and not VERIFY.exists(),'20 MB output already exists'
OUT.mkdir();STAGE.mkdir();shutil.copy2(FULL,STAGE/FULL.name)
for n in DOCS:shutil.copy2(DELIVERY/n,STAGE/n)
files=[FULL.name]+DOCS
print('ARCHIVING_20MB',len(files),'files',flush=True)
run=subprocess.run([str(BZ),'c','-fmt:7z','-l:5','-v:'+str(VOLUME),'-y',str(BASE)]+files,cwd=str(STAGE),capture_output=True)
print('BANDIZIP_EXIT',run.returncode,flush=True)
if run.returncode!=0:print(run.stdout.decode('utf8','replace'));print(run.stderr.decode('utf8','replace'));raise SystemExit(run.returncode)
vols=sorted(OUT.glob(BASE.name+'.*'));assert vols and vols[0].name.endswith('.001')
assert [v.name.rsplit('.',1)[-1] for v in vols]==['%03d'%(i+1) for i in range(len(vols))]
assert all(0<v.stat().st_size<=VOLUME for v in vols)
print('VOLUME_COUNT',len(vols),'MAX_BYTES',max(v.stat().st_size for v in vols),'TOTAL_BYTES',sum(v.stat().st_size for v in vols),flush=True)
run=subprocess.run([str(BZ),'t','-y',str(vols[0])],capture_output=True);assert run.returncode==0
VERIFY.mkdir();run=subprocess.run([str(BZ),'x','-o:'+str(VERIFY),'-y',str(vols[0])],capture_output=True)
assert run.returncode==0,run.stdout.decode('utf8','replace')+run.stderr.decode('utf8','replace')
assert sha(VERIFY/FULL.name)==EXPECTED
for n in DOCS:assert sha(VERIFY/n)==sha(DELIVERY/n),n
rows=[dict(name=v.name,bytes=v.stat().st_size,sha256=sha(v)) for v in vols]
lines=['# TAP 2.0 会师三军 / Three Services United - Discord 20 MB split edition','# Extracted full installation ZIP SHA256: '+EXPECTED,'']+[r['sha256']+'  '+r['name'] for r in rows]
(OUT/'SHA256SUMS_Discord20MB.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
shutil.copy2(DELIVERY/'Discord20MB特供版说明_ZH_EN.md',OUT/'Discord20MB特供版说明_ZH_EN.md')
record=dict(status='PASS',release='TAP 2.0 会师三军 / Three Services United - Discord 20 MB Split Edition',built_at=datetime.datetime.now().astimezone().isoformat(),format='7z multi-volume',declared_limit_bytes=20000000,target_volume_bytes=VOLUME,volume_count=len(rows),total_volume_bytes=sum(r['bytes'] for r in rows),largest_volume_bytes=max(r['bytes'] for r in rows),volumes=rows,full_install_zip=dict(name=FULL.name,bytes=FULL.stat().st_size,sha256=EXPECTED),docs={n:sha(DELIVERY/n) for n in DOCS},archive_test_pass=True,extraction_and_hashes_pass=True,account_or_save_data_included=False)
(A/'discord_20mb_release.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
# README/checksum are outside volumes; all files in this output folder remain far below 20 MB.
for p,expected_name in ((STAGE,'_discord20_staging'),(VERIFY,'_discord20_verify')):
 r=p.resolve();assert r.is_relative_to(A.resolve()) and r.name==expected_name;shutil.rmtree(r)
print(json.dumps(dict(status='PASS',volume_count=len(rows),target_bytes=VOLUME,total_bytes=record['total_volume_bytes']),ensure_ascii=False,indent=2))
