from pathlib import Path
import json,collections
A=Path(__file__).parent;d=json.loads((A/'audit/inventory.json').read_text('utf8'));rows=d['loose'];counter=collections.Counter();top=[]
for r in rows:
 if r['path'].startswith('scripts/client/gui/mods/offhangar2/'):
  part=r['path'][len('scripts/client/gui/mods/offhangar2/'):];counter[part.split('/')[0] if '/' in part else '<root>'+Path(part).suffix]+=1;top.append(r)
print('OH2',sum(counter.values()));print(counter);print('LARGEST',sorted(top,key=lambda r:r['bytes'],reverse=True)[:10]);print('EXT',collections.Counter(Path(r['path']).suffix for r in top))
