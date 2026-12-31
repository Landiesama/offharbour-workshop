from pathlib import Path
import zipfile,json,hashlib,datetime
A=Path(__file__).parent;p=A/'delivery/TAP_2.0_完整安装包_2.3.1.2.zip';m=json.loads((A/'bundle_manifest.json').read_text('utf8'))
with zipfile.ZipFile(p) as z:
 assert z.testzip() is None
 assert set(m['files']).issubset(z.namelist())
 for i,(key,r) in enumerate(m['files'].items()):
  h=hashlib.sha256()
  with z.open(key) as f:
   for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
  assert h.hexdigest()==r['sha256'],key
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
result=dict(status='PASS',zip=str(p),bytes=p.stat().st_size,sha256=h.hexdigest(),file_count=len(m['files']),crc_all_pass=True,all_member_hashes_match=True,verified_at=datetime.datetime.now().astimezone().isoformat())
(A/'bundle_validation.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
