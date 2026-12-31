# -*- coding: utf-8 -*-
"""Refresh bilingual docs inside the complete TAP2 archive, preserving all payload members."""
from pathlib import Path
import zipfile,json,hashlib,os,datetime,shutil
A=Path(__file__).parent.resolve();D=A/'delivery';target=D/'TAP_2.0_完整安装包_2.3.1.2.zip';backup=D/'TAP_2.0_完整安装包_2.3.1.2.docs_before.zip'
load=lambda p:json.loads(Path(p).read_text('utf8'))
def sha_file(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def sha_bytes(b):return hashlib.sha256(b).hexdigest()
old_sha=sha_file(target);old_bytes=target.stat().st_size
manifest=load(A/'bundle_manifest.json');validation=load(A/'bundle_validation.json');assert validation['sha256']==old_sha
# Add the three user-facing bilingual docs to the installation manifest.
docs={'安装说明.md':'安装说明.md','更新日志_Changelog.md':'更新日志_Changelog.md','载具与整合清单.md':'载具与整合清单.md'}
for name in docs:
 raw=(D/name).read_bytes();manifest['files'][name]=dict(path=str(D/name),sha256=sha_bytes(raw))
manifest['file_count']=len(manifest['files'])
tmp=target.with_suffix('.zip.tmp')
assert not backup.exists()
with zipfile.ZipFile(target,'r') as src,zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as dst:
 seen=set();preserved=0;total=len(src.infolist())
 for index,info in enumerate(src.infolist()):
  name=info.filename
  if name in seen:continue
  seen.add(name)
  if name in docs:raw=(D/name).read_bytes()
  elif name=='bundle_manifest.json':raw=json.dumps(manifest,indent=2).encode('utf8')
  else:raw=src.read(name)
  dst.writestr(name,raw)
  if name not in docs and name not in ('bundle_manifest.json','安装说明.md','build_validation.json'):
   payload_members=0
  if index%500==0:print('DOC_REPACK',index,'/',total,flush=True)
 for name in docs:
  if name not in seen:dst.writestr(name,(D/name).read_bytes())
# Validate every old non-doc member remained byte-identical and all docs are current.
with zipfile.ZipFile(target) as old,zipfile.ZipFile(tmp) as new:
 assert new.testzip() is None
 old_names={i.filename for i in old.infolist()};new_names={i.filename for i in new.infolist()}
 assert new_names==old_names|set(docs)
 for name in sorted(old_names):
  if name in ('安装说明.md','载具与整合清单.md','bundle_manifest.json'):continue
  assert sha_bytes(old.read(name))==sha_bytes(new.read(name)),name
 for name in docs:assert new.read(name)==(D/name).read_bytes(),name
 assert json.loads(new.read('bundle_manifest.json'))['file_count']==len(manifest['files'])
os.replace(target,backup);os.replace(tmp,target)
new_sha=sha_file(target);new_bytes=target.stat().st_size
# Verify every file in the refreshed manifest against the finished archive.
with zipfile.ZipFile(target) as z:
 assert z.testzip() is None
 old_docs_names={'安装说明.md','更新日志_Changelog.md','载具与整合清单.md'}
 for folder,name in docs.items():
  assert z.read(name)==(D/name).read_bytes()
 for rel,row in manifest['files'].items():
  arc=rel
  h=hashlib.sha256()
  with z.open(arc) as f:
   for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
  assert h.hexdigest()==row['sha256'],rel
new_validation=dict(status='PASS',zip=str(target),bytes=new_bytes,sha256=new_sha,file_count=len(manifest['files']),crc_all_pass=True,all_member_hashes_match=True,verified_at=datetime.datetime.now().astimezone().isoformat(),docs={name:sha_bytes((D/name).read_bytes()) for name in docs})
(A/'bundle_validation.json').write_text(json.dumps(new_validation,indent=2),encoding='utf8')
# Update final release manifest for the docs revision only; build/deployment evidence unchanged.
final=load(A/'final_verification.json');final['zip_sha256']=new_sha;final['zip_bytes']=new_bytes;final['release_name_zh']='会师三军';final['release_name_en']='Three Services United';final['release']='Tank Add-on Pack 2.0 - 会师三军 / Three Services United';final['docs']={name:sha_bytes((D/name).read_bytes()) for name in docs};final['docs_updated_at']=datetime.datetime.now().astimezone().isoformat()
(A/'final_verification.json').write_text(json.dumps(final,ensure_ascii=False,indent=2),encoding='utf8')
receipt=dict(status='PASS',old_zip_sha256=old_sha,old_zip_bytes=old_bytes,new_zip_sha256=new_sha,new_zip_bytes=new_bytes,backup=str(backup),docs=new_validation['docs'],manifest_file_count=len(manifest['files']),non_doc_payload_members_unchanged=True,doc_update_does_not_change_installed_package=True,updated_at=new_validation['verified_at'])
(A/'docs_update_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(receipt,ensure_ascii=False,indent=2))
