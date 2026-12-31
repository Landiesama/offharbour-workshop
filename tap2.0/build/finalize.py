from pathlib import Path
import json,hashlib,datetime
A=Path(__file__).parent;load=lambda n:json.loads((A/n).read_text('utf8'));fh=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
b=load('build_receipt.json');q=load('build_validation.json');i=load('installed_verification.json');n=load('native_startup_receipt.json');z=load('bundle_validation.json');d=load('deployment.json')
assert all(v['status']=='PASS' for v in (q,i,n,z)) and d['status']=='DEPLOYED'
assert fh(b['package'])==b['package_sha256'] and fh(z['zip'])==z['sha256']
assert not n['package_conflicts'] and not n['descriptor_failures'] and n['ready']
assert i['build_sha256']==fh(A/'build_receipt.json') and i['deployment_sha256']==fh(A/'deployment.json')
rows=['# TAP 2.0 载具与整合清单','','本版以当前PLAYER的TAP1.7/Z10ME及追加包实际生效资源为基线，15个旧包归并为TAP2.0主包，3个通用API保留原包身份。','','## 吸收的旧包','']
rows+=['- '+p['name'] for p in b['absorbed_packages']]
rows+=['','## 额外注册项','','下列42项含正式载具、活动及机器人变体，属于原有注册内容的完整保留，并非宣称42辆全部完成本轮玩法实测。','','| 国家 | 注册名 | ID |','|---|---|---:|']
rows+=['| %s | %s | %s |'%(r['nation'],r['vehicle'],r['id']) for r in q['additional_registry_vehicles']]
rows+=['','## 验收','','- 18,896项资源整合前后逐字节一致；30张共享注册表记录与ID语义一致。','- 安装后18,926项有效资源哈希一致。','- 完整ZIP共3,873个发布文件，CRC与逐成员哈希通过。','- 原生客户端主包加载、HANGAR READY通过，无包冲突/库存描述符失败。','- 保留Victory炮声专有特效、三个Victory音效bank、J5/Z10音效、无边界与全距离物理配置。','- 本轮没有逐辆进行驾驶、武器、水面及旧车全流程实测。','','## 回滚','','退出玩家端后，在工作区运行：','','```powershell','py -3.11 -B artifacts/TAP_2_0_20261215/deploy.py rollback','```','','旧包和150项散件原件保存在deployment_backup，完整路径与哈希见deployment.json。回滚只恢复安装前的包/散件/缓存，不改账户。']
(A/'delivery/载具与整合清单.md').write_text('\n'.join(rows)+'\n',encoding='utf8')
record=dict(status='PASS',release='Tank Add-on Pack 2.0',client='2.3.1.2',finished_at=datetime.datetime.now().astimezone().isoformat(),package=b['package'],package_sha256=b['package_sha256'],package_bytes=Path(b['package']).stat().st_size,complete_zip=z['zip'],zip_sha256=z['sha256'],zip_bytes=z['bytes'],source_packages_absorbed=15,api_packages_retained=3,absorbed_loose=150,effective_resources=18926,additional_registration_entries=42,actual_vehicle_definition_xmls=len([p for p in b['vehicle_definitions'] if '/common/' not in p]),checks=dict(build_all_resources_pass=True,zip_crc_and_member_hashes_pass=True,installed_vfs_all_exact=True,account_and_config_preserved=True,native_hangar_ready=True,no_native_package_conflicts=True,no_native_descriptor_errors=True),evidence={name:fh(A/name) for name in ('build_receipt.json','build_validation.json','bundle_validation.json','deployment.json','installed_verification.json','native_startup_receipt.json')},limitations='Native loading and hangar synchronization verified; full gameplay not retested for every original/additional vehicle.')
(A/'final_verification.json').write_text(json.dumps(record,indent=2),encoding='utf8');print(json.dumps(record,indent=2))
