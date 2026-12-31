"""Prepare an independent vehicle's read-only structural base before opening 3D."""
from .vehicles import clone_host
from .vehicle_setup import validate_vehicle_settings


def prepare_vehicle_base(sources,values,preferred_host=None):
    errors=validate_vehicle_settings(values)
    if errors:raise ValueError('\n'.join(errors))
    nation=values['nation'];level=int(values['level']);kind=values['class']
    catalog=sources.catalog(nation)
    candidates=[v for v in catalog if 'secret' not in v['tags'].split() and (preferred_host is None or v['name']==preferred_host)]
    requested_name=values['name']
    used_names={item['name'] for item in catalog}
    from .id_inventory import scan_installed_ids
    inventory=scan_installed_ids(sources,[nation])
    if inventory.get('errors'):
        raise ValueError('已装模组名称扫描未完成：'+'; '.join(str(error) for error in inventory['errors'][:5]))
    used_names.update(record['name'] for record in inventory.get('records',[])
                      if record.get('nation')==nation and record.get('kind')=='vehicle')
    vehicle_name=requested_name
    suffix=2
    while vehicle_name in used_names:
        marker='_TW'+str(suffix)
        vehicle_name=requested_name[:64-len(marker)]+marker
        suffix+=1
    def score(v):
        same=kind in v['tags'].split()
        try:distance=abs(int(v['level'])-level)
        except ValueError:distance=99
        return (not same,distance,v['name'])
    failures=[]
    for item in sorted(candidates,key=score):
        host=item['name'];prefix='scripts/item_defs/vehicles/'+nation+'/'
        try:
            definition=sources.xml(prefix+host+'.xml')
            chassis=definition.find('chassis');turrets=definition.find('turrets0')
            if chassis is None or not len(chassis) or turrets is None or not len(turrets):continue
            roles={'chassis':chassis[0],'hull':definition.find('hull'),'turret':turrets[0]}
            models={}
            for role,element in roles.items():
                if element is None:raise ValueError('模板缺少'+role)
                model=(element.findtext('models/undamaged') or '').strip()
                if not model:raise ValueError('模板缺少'+role+'完整模型引用')
                sources.read(model);models[role]=model
            # This is an in-memory dry run: allocate a fresh registration and verify
            # original component IDs and physics keys with the real export adapter.
            clone=clone_host(sources,nation,host,vehicle_name,display_name=values['display_name'],level=level,vehicle_class=kind,price=int(values['price']),health=int(values['health']))
            from .native import parse_xml
            hierarchy={}
            for role,model_ref in models.items():
                model=parse_xml(sources.read(model_ref)[0])
                visual_ref=(model.findtext('nodefullVisual') or model.findtext('nodelessVisual') or '').strip()
                if not visual_ref:raise ValueError(role+'模板缺少visual引用')
                if not visual_ref.endswith('.visual_processed'):visual_ref+='.visual_processed'
                visual=parse_xml(sources.read(visual_ref)[0])
                def names(e):
                    result=[]
                    for node in e.findall('node'):
                        name=node.findtext('identifier')
                        if name:result.append(name)
                        result.extend(names(node))
                    return result
                hierarchy[role]=names(visual)
                if not hierarchy[role]:raise ValueError(role+'模板缺少骨架层级')
            exact=str(item['level'])==str(level) and kind in item['tags'].split()
            return {'host':host,'name':vehicle_name,'requested_name':requested_name,'name_adjusted':vehicle_name!=requested_name,'nation':nation,'requested_level':level,'requested_class':kind,'template_level':str(item['level']),'template_tags':item['tags'],'exact_match':exact,'vehicle_id_preview':clone['vehicle_id'],'id_scan':clone.get('id_inventory',{}).get('counts',{}),'models':models,'hierarchy_nodes':{k:len(v) for k,v in hierarchy.items()},'status':'prepared','strategy':{'independent_registration':True,'inherit_chassis_hull_hierarchy':True,'remove_unbound_optional_tracks':True,'remove_collector_purchase_gate':True,'normal_conversion_rule':'wot_N_only_v1'},'note':('内部名 '+requested_name+' 已占用，自动改为 '+vehicle_name+'；'+('已准备同国家同等级同车型底层' if exact else '当前客户端无完整匹配模板；已选同国家最近可用底层，车辆仍按所选等级和车型登记。')) if vehicle_name!=requested_name else ('已准备同国家同等级同车型底层' if exact else '当前客户端无完整匹配模板；已选同国家最近可用底层，车辆仍按所选等级和车型登记。')}
        except (ValueError,FileNotFoundError,KeyError) as error:
            failures.append(host+': '+str(error))
    raise ValueError('该国家没有可用于独立新车的完整底层模板。\n'+'\n'.join(failures[:5]))
