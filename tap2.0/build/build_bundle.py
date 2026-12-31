# -*- coding: utf-8 -*-
"""Prepare complete current-player installation archive without account/save data."""
from pathlib import Path
import json,hashlib,zipfile,datetime
A=Path(__file__).parent;ROOT=Path('H:/WOT_PLAYER');load=lambda p:json.loads(Path(p).read_text('utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
d=load(A/'build_receipt.json');inv=load(A/'audit/inventory.json');manifest={}
for r in d['external_loose']:
 key=r['path']
 if key=='readme.txt' or key=='gui/unbound/res_map.json' or key.startswith('gui/gameface/_dist/'):continue
 src=ROOT/'res_mods/2.3.1.2'/key;assert sha(src.read_bytes())==r['sha256'];manifest['res_mods/2.3.1.2/'+key]=dict(path=str(src),sha256=r['sha256'])
# Include exact core entry points, config and audio load table as external files.
for key in ('scripts/client/gui/mods/mod_offhangar2.pyc','scripts/client/gui/mods/mod_w231_delivery.pyc','audioww/audio_mods.xml'):
 src=ROOT/'res_mods/2.3.1.2'/key;manifest['res_mods/2.3.1.2/'+key]=dict(path=str(src),sha256=sha(src.read_bytes()))
for row in d['retained_api_packages']:
 src=A/'delivery/dependencies'/row['name'];manifest['mods/2.3.1.2/'+row['name']]=dict(path=str(src),sha256=row['sha256'])
manifest['mods/2.3.1.2/TankAddonPack_2.0.wotmod']=dict(path=d['package'],sha256=d['package_sha256'])
# Core uses client-root auxiliary mission and launch switches; preserve existing values.
for name in ('app_type.xml','offline_autologin.flag','oh2_rng_off.flag','missions.json','daily_missions.json'):
 p=ROOT/name
 if p.is_file():manifest[name]=dict(path=str(p),sha256=sha(p.read_bytes()))
notes='''# Tank Add-on Pack 2.0

客户端：World of Tanks 2.3.1.2，离线运行库沿用本机PLAYER的Offhangar2 5.24。

整合范围：原TAP1.7（现Z10ME_TAP）、武直Z10ME、J-5 HE50、HMS Victory、KV222、ZBD86A以及现有其它附加载具/玩法模块。15个旧载具/玩法包已归并为一个TankAddonPack_2.0.wotmod；原脚本与模型按实际有效覆盖顺序保留。3个界面API保留原包身份，并随本安装ZIP交付。完整清单见资源与车辆列表。

Victory保留炮声档位/专有特效与5个飞机舰船音效bank，保留无边界开关和水面跟随配置。KV222、武直飞行、歼五飞控、ZBD86水面与碰撞机制均按当前生效字节码保留。

安装：退出客户端，移出本次清单列出的15个旧包，将mods与res_mods及所需客户端根辅助文件合入同版客户端；本机已由事务脚本安装。旧包与本次吸收的150项散件都存入部署备份，避免和新包重复或抢覆盖。不要把旧TAP/Z10ME/Victory/J5/KV222/ZBD86等包再并排放回。

完整ZIP含当前兼容离线核心、商店资源、API及玩家配置，不包含account.dat、密码或存档。配置基于当前PLAYER，复制到其它已定制客户端时应合并其config.json而不是覆盖个人设置。新建账户的载具通过原有商店获得；不会自动复制本机车库。

disabled包、历史备份和开发probe/check未激活、不加入整合。现有车辆数据与账户应匹配，若使用其它账户引用了当前未安装车型，先恢复该车型定义。

验收：构建核验/部署核验/原生车库启动记录分别在build_validation.json、deployment.json、native_startup_receipt.json。资源一致性不等同于每辆车全流程驾驶与射击验收。
'''
(A/'delivery/安装说明.md').write_text(notes,encoding='utf8');(A/'bundle_manifest.json').write_text(json.dumps(dict(status='PASS',files=manifest,file_count=len(manifest)),indent=2),encoding='utf8')
output=A/'delivery/TAP_2.0_完整安装包_2.3.1.2.zip'
with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
 for index,(rel,row) in enumerate(sorted(manifest.items())):
  z.write(row['path'],rel)
  if index%1000==0:print('BUNDLE',index,'/',len(manifest),flush=True)
 z.write(A/'delivery/安装说明.md','安装说明.md')
 for name in ('build_validation.json','bundle_manifest.json'):
  if (A/name).exists():z.write(A/name,name)
print('BUNDLE_DONE',output,output.stat().st_size)
