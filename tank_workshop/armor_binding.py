"""Commit a fully prepared native collision candidate to one vehicle export."""
from .armor_native_export import prepare_native_armor


def apply_native_armor(scene,sources,nation,name,vehicle,files,plan=None):
    prepared=prepare_native_armor(scene,sources,nation,name,vehicle,plan)
    if not prepared.get('enabled') or prepared.get('status') == 'not_required':
        return vehicle,{k:v for k,v in prepared.items() if k not in ('vehicle_xml','private_files')}
    if not prepared.get('exportable') or prepared.get('vehicle_xml') is None:
        raise ValueError('原配Havok导出准备未通过，未写入碰撞资源。')
    payload=prepared['private_files']
    conflicts=set(payload).intersection(files)
    if conflicts:raise ValueError('私有碰撞资源路径冲突：'+', '.join(sorted(conflicts)))
    files.update(payload)
    report={k:v for k,v in prepared.items() if k not in ('vehicle_xml','private_files')}
    report['private_paths']=sorted(payload)
    report['private_file_count']=len(payload)
    return prepared['vehicle_xml'],report
