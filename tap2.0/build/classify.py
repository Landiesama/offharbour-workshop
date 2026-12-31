from pathlib import Path
import json,collections
A=Path(__file__).parent;d=json.loads((A/'audit/inventory.json').read_text('utf8'))
counts=collections.Counter();scripts=[]
for r in d['loose']:
 p=r['path'];prefix='/'.join(p.split('/')[:4]);counts[prefix]+=1
 if p.startswith('scripts/client/') and (not p.startswith('scripts/client/gui/mods/offhangar2/') or 'victory' in p):scripts.append(p)
(A/'audit/loose_categories.json').write_text(json.dumps(dict(sorted(counts.items())),indent=2),encoding='utf8');(A/'audit/loose_runtime.txt').write_text('\n'.join(scripts),encoding='utf8')
print('\n'.join('%s %d'%(k,v) for k,v in counts.most_common(30)));print('OTHER_SCRIPTS',len(scripts));print('\n'.join(scripts[:80]))
