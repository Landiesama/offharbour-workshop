"""Checks for the shared/local gun effects path verified on FV4201 183."""
from pathlib import Path, PurePosixPath
from .native import parse_xml

REGISTRY='scripts/item_defs/vehicles/common/gun_effects.xml'


def loose_registry_path(sources):
    root=getattr(sources,'root',None);version=getattr(sources,'version',None)
    if root is None or not version:return None
    path=Path(root)/'res_mods'/str(version)/REGISTRY
    return path if path.is_file() else None


def check_vehicle_guns(read,vehicle_rel,*,loose_registry=None):
    from .load_diagnostics import Finding
    from .native_assembly import _effective_gun
    findings=[]
    def add(code,status,path,reason,remedy,**details):
        findings.append(Finding('gun.'+code,status,str(path),reason,remedy,details))
    def raw(rel):
        value=read(rel)
        return value[0] if isinstance(value,tuple) else value
    def xml(rel):return parse_xml(raw(rel),item_defs=True)
    try:vehicle=xml(vehicle_rel)
    except (OSError,ValueError,KeyError):return findings  # Definition reader reports this.
    name=PurePosixPath(vehicle_rel).stem
    private=[g for turrets in vehicle if turrets.tag.startswith('turrets')
             for turret in turrets for holder in turret.findall('guns')
             for g in holder if g.tag.startswith('Gun_'+name+'_')]
    if not private:return findings
    nation=PurePosixPath(vehicle_rel).parent.name
    guns_path='scripts/item_defs/vehicles/'+nation+'/components/guns.xml'
    try:registry=xml(guns_path)
    except (OSError,ValueError,KeyError) as error:
        add('registry','fail',guns_path,'私有火炮登记表读取失败：'+str(error),'重新生成完整的火炮 ID 与 shared 登记。');return findings
    try:effects=xml(REGISTRY)
    except (OSError,ValueError,KeyError) as error:
        add('effects_registry','fail',REGISTRY,'炮口效果登记表读取失败：'+str(error),'导出被引用的炮口效果登记。');return findings
    for gun in private:
        path=vehicle_rel+' :: '+gun.tag
        shared=registry.find('shared/'+gun.tag)
        valid=(gun.text or '').strip()=='shared' and shared is not None and len(registry.findall('ids/'+gun.tag))==1
        add('shared_installation','pass' if valid else 'fail',path,
            '私有火炮 shared 定义、唯一 ID 与逐车 shared 引用配套。' if valid else '私有火炮未采用完整的 shared 定义与逐车 shared 引用；内联路径可能静默得到 effects=None。',
            '在 guns.xml/shared 中定义完整火炮，车辆安装节点文本写 shared，并保留显式 effects 覆盖。')
        if not valid:continue
        effective=_effective_gun(gun,registry);key=(effective.findtext('effects') or '').strip()
        effect=effects.find(key) if key else None
        add('effect_resolution','pass' if effect is not None else 'fail',path,
            '炮口效果名称解析成功：'+key if effect is not None else '炮口效果缺失或名称未登记：'+key,
            '确保逐车 effects 与 common/gun_effects.xml 中的条目名称一致。',effect=key)
        if effect is None:continue
        sound=effect.find('.//shotSound');pc=(sound.findtext('wwsoundPC') or '').strip() if sound is not None else ''
        npc=(sound.findtext('wwsoundNPC') or '').strip() if sound is not None else ''
        add('shot_sound','pass' if pc and npc else 'fail',path,
            '玩家/NPC 炮声事件：'+pc+' / '+npc if pc and npc else '炮口效果缺少玩家或 NPC 炮声事件。',
            '补齐 shotSound/wwsoundPC 与 wwsoundNPC；MP3 试听文件不参与游戏播放。',player_event=pc,npc_event=npc)
        if loose_registry:
            try:
                loose=parse_xml(Path(loose_registry).read_bytes(),item_defs=True);actual=loose.find(key)
                from .package_integration import _signature
                matching=actual is not None and _signature(actual)==_signature(effect)
                add('loose_shadow','pass' if matching else 'warning',loose_registry,
                    '高优先级 loose 表与导出效果一致。' if matching else '高优先级 loose 表缺少或覆盖该效果，单独安装 wotmod 仍可能失效。',
                    'GUI 直接安装会先备份并同步缺失登记；外部导出须同步该表。同名内容冲突须先解决。',effect=key)
                if actual is not None and not matching:
                    add('loose_collision','fail',loose_registry,'同名炮口效果内容与导出不一致：'+key,'核实同名来源，不覆盖现有不同内容。')
            except (OSError,ValueError) as error:
                add('loose_shadow','fail',loose_registry,'高优先级炮口表读取失败：'+str(error),'修复实际生效表后重新导出。')
        for node in effect.iter('file'):
            ref=(node.text or '').strip()
            if not ref:continue
            resolved=None
            for candidate in (ref,ref+'bin') if ref.endswith('.eff') else (ref,):
                try:raw(candidate);resolved=candidate;break
                except (OSError,KeyError):pass
            add('particle_resource','pass' if resolved else 'fail',ref,
                '粒子资源存在：'+resolved if resolved else '炮口粒子资源缺失：'+ref,
                '保留原版粒子依赖或导出自定义粒子；支持客户端 .effbin 编译资源。')
        positions={n.text.strip() for n in effect.findall('effects/*/position') if n.text and n.text.strip()!='Scene Root'}
        if not positions:continue
        model=(effective.findtext('models/undamaged') or '').strip()
        try:
            model_xml=xml(model)
            visual=(model_xml.findtext('nodefullVisual') or model_xml.findtext('nodelessVisual') or '').strip()
            if not visual:raise ValueError('model 未引用 visual')
            visual=visual if visual.endswith('.visual_processed') else visual+'.visual_processed'
            nodes={n.text.strip() for n in xml(visual).iter('identifier') if n.text}
            missing=sorted(positions-nodes)
            add('muzzle_nodes','fail' if missing else 'pass',model,
                '炮口挂点缺失：'+', '.join(missing) if missing else '炮口特效挂点存在：'+', '.join(sorted(positions)),
                '按效果中的 position 导出真实 visual 挂点及变换。',required_nodes=sorted(positions))
        except (OSError,ValueError,KeyError) as error:
            add('muzzle_nodes','fail',model or path,'炮口模型/挂点链读取失败：'+str(error),'检查火炮 models/undamaged → model → visual 引用。')
    return findings
