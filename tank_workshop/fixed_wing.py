"""Fixed-wing model acquisition only; no flight or game-runtime configuration."""
from pathlib import Path
from .core import Scene
from .vehicle_setup import resource_name_from_display


def import_fixed_wing_model(path, display_name=None):
    source = Path(path).resolve()
    if source.is_dir():
        preferred = source / (source.name + '.obj')
        choices = sorted(p for p in source.iterdir() if p.suffix.lower() in ('.obj', '.zip'))
        if preferred.is_file():
            source = preferred
        elif len(choices) == 1:
            source = choices[0]
        else:
            raise ValueError('目录中有多个或没有模型文件，请选择具体 OBJ / ZIP。')
    if not source.is_file() or source.suffix.lower() not in ('.obj', '.zip'):
        raise ValueError('请选择存在的 OBJ / ZIP 外部模型。')
    name = (display_name or source.stem).strip()
    if not name:
        raise ValueError('固定翼工程名称为空。')
    scene = Scene()
    scene.settings.update(vehicle={'name':resource_name_from_display(name), 'display_name':name},
        workbench_category='fixed_wing_external', model_source='obj',
        fixed_wing={'version':1, 'stage':'model_import', 'display_name':name},
        workflow={'mode':'new', 'source':'obj', 'aircraft_type':'fixed_wing', 'step':'model_import'},
        external_model_import={'path':str(source), 'format':source.suffix.lower()[1:]},
        export_normal_sign=-1, normal_conversion_rule='wot_N_only_v1')
    imported = scene.import_zip(source) if source.suffix.lower()=='.zip' else scene.import_obj(source, use_groups=True)
    if not imported or not any(len(mesh.indices) for mesh in scene.meshes.values()):
        raise ValueError('外部模型没有可显示的三角面。')
    root = scene.add_empty(name + ' · 机体')
    root.role = 'airframe'
    root.settings['aircraft_role'] = 'airframe_root'
    for node in imported:
        scene.reparent(node.uuid, root.uuid, keep_world=True)
        node.settings['aircraft_role'] = 'airframe'
    scene.settings['fixed_wing']['root_id'] = root.uuid
    return scene
