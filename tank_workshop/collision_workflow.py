"""Complete client collision workflow: project intent -> three branches -> one package.

No live client writes. SDK writer support is explicit; user-reported runtime
acceptance is a separate evidence record, never a generated property of a build.
"""
from copy import deepcopy
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
import numpy as np

ROLES = ('hull', 'chassis', 'turret', 'gun')
STEMS = dict(hull='Hull', chassis='Chassis', turret='Turret_01', gun='Gun_01')
NATIONS = dict(china='chinese', ussr='russian', germany='german', usa='american',
               france='french', uk='british', japan='japanese', czech='czech',
               sweden='swedish', poland='polish', italy='italian')
MODULE_KEYS = dict(gun='gun', gun_breech='gunBreech', track_left='leftTrack',
                   track_right='rightTrack', suspension='suspension')
SHA = lambda raw: hashlib.sha256(raw).hexdigest()


def has_collision_geometry(scene):
    return any(s.get('provenance') == 'collision_obj' for s in scene.settings.get('armor_surfaces', []))


def component_elements(vehicle):
    try:
        turret = vehicle.find('turrets0')[0]
        result = dict(hull=vehicle.find('hull'), chassis=vehicle.find('chassis')[0],
                      turret=turret, gun=turret.find('guns')[0])
    except (TypeError, IndexError, AttributeError) as error:
        raise ValueError('完整碰撞导出需要车体、第一底盘、第一炮塔及第一火炮。') from error
    if any(value is None for value in result.values()):
        raise ValueError('车辆定义缺少四个主组件。')
    return result


def _vec(text, context):
    try:
        value = np.asarray([float(x) for x in text.split()], dtype=float)
    except (AttributeError, ValueError) as error:
        raise ValueError('缺少组件挂点：' + context) from error
    if value.shape != (3,) or not np.isfinite(value).all():
        raise ValueError('组件挂点应为三个有限数值：' + context)
    return value


def component_origins(vehicle):
    """Read actual exported XML mounts, not donor vehicle dimensions."""
    blocks = component_elements(vehicle)
    hull = _vec(blocks['chassis'].findtext('hullPosition'), 'hullPosition')
    turret = hull + _vec(blocks['hull'].findtext('turretPositions/turret'), 'turretPosition')
    gun = turret + _vec(blocks['turret'].findtext('gunPosition'), 'gunPosition')
    return dict(chassis=np.zeros(3), hull=hull, turret=turret, gun=gun)


def _material_defaults(sources):
    common = sources.xml('scripts/item_defs/vehicles/common/vehicle.xml')
    holder = common.find('materials')
    if holder is None:
        raise ValueError('原生共用装甲材料定义缺失。')
    return {node.tag: node for node in holder}


def _zero_hp_device(node):
    try:
        return node.find('extra') is not None and float(node.findtext('vehicleDamageFactor', '1')) == 0
    except (ValueError, AttributeError):
        return False


def resolve_module(role, module_kind, category, defaults):
    if category != 'special_module':
        return None, 'not_a_module'
    if module_kind:
        key = MODULE_KEYS.get(module_kind, module_kind)
        if key not in defaults or not _zero_hp_device(defaults[key]):
            raise ValueError('模块身份缺少原生零车体伤害设备绑定：' + str(module_kind))
        return key, 'EXPLICIT_NATIVE_DEVICE'
    # Only a unique native zero-HP device belonging to this exact role may be
    # inferred. This is recipe provenance, not an edit to the user's project.
    candidates = {'gun': ('gun', 'gunBreech'), 'chassis': ('leftTrack', 'rightTrack'),
                  'hull': (), 'turret': ()}[role]
    available = [key for key in candidates if key in defaults and _zero_hp_device(defaults[key])]
    if len(available) != 1:
        raise ValueError('外部模块请指定身份；当前部件候选不唯一：' + role)
    return available[0], 'DERIVED_UNIQUE_ZERO_HP_DEVICE_IN_NATIVE_ROLE'


def collect_component_inputs(scene, vehicle, sources):
    """Freeze per-face intent and world->component conversion without scene mutation."""
    origins = component_origins(vehicle)
    defaults = _material_defaults(sources)
    grouped = {role: dict(positions=[], indices=[], face_intents=[], surfaces=[]) for role in ROLES}
    overrides = scene.settings.get('armor_design', {}).get('overrides', {})
    known_ids = set()
    for surface in scene.settings.get('armor_surfaces', []):
        sid = str(surface.get('id', ''))
        if not sid or sid in known_ids:
            raise ValueError('碰撞表面ID缺失或重名：' + sid)
        known_ids.add(sid)
        role = surface.get('role') or (surface.get('source_part') or {}).get('role')
        if role not in grouped:
            raise ValueError('碰撞表面需要明确四组件归属：' + sid)
        p = np.asarray(surface['positions'], dtype=float)
        f = np.asarray(surface['indices'])
        matrix = np.asarray(surface.get('matrix', np.eye(4)), dtype=float)
        if p.ndim != 2 or p.shape[1] != 3 or f.ndim != 2 or f.shape[1] != 3 or not np.issubdtype(f.dtype, np.integer):
            raise ValueError('碰撞网格需要Nx3顶点与Mx3整数三角形：' + sid)
        if not len(p) or not len(f) or f.min() < 0 or f.max() >= len(p) or not np.isfinite(p).all():
            raise ValueError('碰撞几何为空、越界或含非有限值：' + sid)
        if matrix.shape != (4, 4) or not np.isfinite(matrix).all() or not np.allclose(matrix[3], [0, 0, 0, 1], rtol=0, atol=1e-10):
            raise ValueError('碰撞矩阵应为有限仿射矩阵：' + sid)
        if np.linalg.det(matrix[:3, :3]) <= 1e-12:
            raise ValueError('碰撞矩阵需要正向非退化变换：' + sid)
        local = p @ matrix[:3, :3].T + matrix[:3, 3] - origins[role]
        if len(surface.get('thickness', [])) != len(f) or len(surface.get('armor_types', [])) != len(f):
            raise ValueError('逐面装甲数据覆盖不全：' + sid)
        edits = overrides.get(sid, {})
        for index in edits:
            if not str(index).isdigit() or not 0 <= int(index) < len(f):
                raise ValueError('逐面修改索引已过期：' + sid + '/' + str(index))
        target = grouped[role]
        offset = len(target['positions'])
        target['positions'].extend(local.tolist())
        target['indices'].extend((f + offset).tolist())
        target['surfaces'].append(sid)
        for index in range(len(f)):
            edit = edits.get(str(index), edits.get(index, {}))
            thickness = edit.get('thickness', surface['thickness'][index])
            if thickness is None or not math.isfinite(float(thickness)) or float(thickness) < 0:
                raise ValueError('逐面厚度需要非负有限毫米值：' + sid)
            category = edit.get('armor_type', surface['armor_types'][index])
            if category not in ('armor', 'spaced', 'special_module'):
                raise ValueError('未知受击分类：' + str(category))
            module = edit.get('module_kind', surface.get('module_kind'))
            key, provenance = resolve_module(role, module, category, defaults)
            target['face_intents'].append(dict(face_1based=len(target['face_intents']) + 1,
                source_surface=sid, source_triangle=index, thickness_mm=float(thickness),
                armor_type=category, module_kind=module, native_key=key, resolution=provenance,
                derived_identity_is_user_explicit=False if provenance.startswith('DERIVED') else None))
    stale = set(overrides) - known_ids
    if any(overrides[sid] for sid in stale):
        raise ValueError('逐面修改引用不存在的碰撞表面：' + ', '.join(sorted(stale)))
    if any(not grouped[role]['indices'] for role in ROLES):
        raise ValueError('三分支完整替换需要四个主组件都有新碰撞几何。')
    for role, row in grouped.items():
        row.update(role=role, origin_vehicle_m=origins[role].tolist())
    return grouped


def _replace(parent, tag, element):
    old = parent.findall(tag)
    position = list(parent).index(old[0]) if old else len(parent)
    for node in old:
        parent.remove(node)
    parent.insert(position, deepcopy(element))


def _xml_signature(node):
    return node.tag, tuple(sorted(node.attrib.items())), (node.text or '').strip(), tuple(_xml_signature(x) for x in node)


def _protected_xml(vehicle):
    result = deepcopy(vehicle)
    for role, node in component_elements(result).items():
        for tag in ('armor', 'primaryArmor') if role in ('hull', 'turret') else ('armor',):
            for child in node.findall(tag):
                node.remove(child)
        hit = node.find('hitTester/collisionModelClient')
        if hit is not None:
            hit.text = 'CLIENT_RESOURCE'
    return _xml_signature(result)


def geometry_digest(component):
    """Stable local geometry identity; excludes thickness so armor edits can reuse solids."""
    positions = np.ascontiguousarray(component['positions'], dtype='<f8')
    indices = np.ascontiguousarray(component['indices'], dtype='<i8')
    header = json.dumps(dict(schema=1, positions=list(positions.shape), indices=list(indices.shape)), sort_keys=True).encode('ascii')
    return SHA(header + positions.tobytes() + indices.tobytes())


def validate_prepared_geometry(raw, role, component):
    from .collision_geometry import validate_component
    return validate_component(raw, role=role, expected_positions=component['positions'],
                              expected_indices=component['indices'], max_error_m=0.004)


def load_geometry_recipe(path, components):
    """Require a complete prepared solid graph bound to this exact local geometry."""
    path = Path(path).resolve()
    recipe = json.loads(path.read_text(encoding='utf-8-sig'))
    if recipe.get('schema') != 'workshop.complete_collision_geometry.v1' or set(recipe.get('components', {})) != set(ROLES):
        raise ValueError('完整物理输入需要四组件的workshop.complete_collision_geometry.v1清单。')
    result = {}
    for role, component in components.items():
        row = recipe['components'][role]
        if row.get('input_geometry_sha256') != geometry_digest(component):
            raise ValueError('物理输入与当前部件局部几何不同，需重建该部件凸分解：' + role)
        source = Path(row['source_havok'])
        if not source.is_absolute():
            source = path.parent / source
        raw = source.read_bytes()
        if SHA(raw) != row['sha256']:
            raise ValueError('完整物理输入Havok哈希已变化：' + role)
        validation = validate_prepared_geometry(raw, role, component)
        if validation.get('compound_shape_item') != int(row['shape_item']):
            raise ValueError('物理输入清单compound编号与实际三分支根图不符：' + role)
        result[role] = dict(raw=raw, shape_item=int(row['shape_item']),
                            recipe=str(path), source=str(source.resolve()))
    return result


def capture_geometry_recipe(scene, sources, vehicle, candidates, output_path, *, runtime_evidence=None):
    """Record explicit prepared solids after strict geometry/branch validation.

    This captures existing convex decomposition; it does not invent a convex
    hull of a concave vehicle. Changed geometry requires freshly prepared input.
    """
    from .collision_geometry import validate_component
    output = Path(output_path).resolve()
    client_root = getattr(sources, 'root', None)
    if client_root is not None and output.is_relative_to(Path(client_root).resolve()):
        raise ValueError('完整物理输入清单与geometry_inputs需放在客户端目录外。')
    if output.exists() or set(candidates) != set(ROLES):
        raise ValueError('输入清单需新文件名和四个已制作完整组件。')
    components = collect_component_inputs(scene, vehicle, sources)
    rows = {}
    staged = []
    for role, component in components.items():
        source = Path(candidates[role]).resolve()
        raw = source.read_bytes()
        check = validate_component(raw, role=role, expected_positions=component['positions'],
                                   expected_indices=component['indices'], max_error_m=0.004)
        shape = check.get('compound_shape_item')
        if not shape:
            raise ValueError('已制作输入缺少新physics/trigger共用compound：' + role)
        rows[role] = dict(source_havok='geometry_inputs/' + STEMS[role] + '.havok',
            sha256=SHA(raw), shape_item=shape, input_geometry_sha256=geometry_digest(component),
            validation=check)
        staged.append((role, raw))
    folder = output.parent / 'geometry_inputs'
    if folder.exists():
        raise ValueError('物理输入目录已存在，请选择新的输出目录。')
    output.parent.mkdir(parents=True, exist_ok=True)
    folder.mkdir()
    created = []
    try:
        for role, raw in staged:
            target = folder / (STEMS[role] + '.havok')
            with target.open('xb') as stream:
                created.append(target)
                stream.write(raw)
        recipe = dict(schema='workshop.complete_collision_geometry.v1', sdk='20200200',
            components=rows, input_scope='prepared exact local solid decomposition; geometry changes invalidate this recipe',
            runtime_evidence=runtime_evidence or dict(source='not_tested', passed=False))
        with output.open('x', encoding='utf-8') as stream:
            created.append(output)
            json.dump(recipe, stream, ensure_ascii=False, indent=2)
    except Exception:
        for target in reversed(created):
            if target.resolve() == output or target.resolve().parent == folder:
                target.unlink()
        if folder.resolve().parent == output.parent:
            folder.rmdir()
        raise
    return recipe


def prepare_complete_collision(scene, sources, nation, name, vehicle, *, templates=None, geometry_recipe=None):
    """Build all three branches for all four components, returning uncommitted bytes."""
    if nation not in NATIONS or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', name):
        raise ValueError('私有碰撞资源需要有效国家与ASCII内部车名。')
    from .collision_geometry import build_component
    inputs = collect_component_inputs(scene, vehicle, sources)
    recipe_path = geometry_recipe or scene.settings.get('collision_geometry_recipe')
    if not recipe_path:
        raise ValueError('完整碰撞导出需要先绑定三分支物理输入清单；它记录凸分解、Havok哈希和当前部件局部几何哈希。')
    solids = load_geometry_recipe(recipe_path, inputs)
    candidate = deepcopy(vehicle)
    original_blocks = component_elements(vehicle)
    private = {}
    rows = []
    prefix = 'vehicles/%s/%s/collision_client/' % (NATIONS[nation], name)
    for role, node in component_elements(candidate).items():
        if templates and role in templates:
            raw = bytes(templates[role]); origin = 'explicit_template_bytes'
        else:
            logical = original_blocks[role].findtext('hitTester/collisionModelClient')
            if not logical:
                raise ValueError('完整碰撞制作缺少原生模板引用：' + role)
            from .havok_mesh import collision_reference
            reference = collision_reference(logical.strip())
            raw, origin = sources.read(reference)
        solid = solids[role]
        payload = build_component(solid['raw'], role, inputs[role]['positions'], inputs[role]['indices'], inputs[role]['face_intents'],
                                  native_template=raw, compound_input={'raw': solid['raw'], 'shape_item': solid['shape_item']})
        armor = ET.Element('armor')
        for key, value in payload['armor'].items():
            entry = ET.SubElement(armor, key)
            if isinstance(value, dict):
                entry.text = format(float(value['thickness_mm']), '.12g')
                if value.get('armor_type') == 'special_module':
                    previous = original_blocks[role].find('armor/' + key)
                    if previous is not None:
                        for child in previous:entry.append(deepcopy(child))
                        factor = previous.findtext('vehicleDamageFactor')
                        if factor is not None and float(factor) != 0:
                            raise ValueError('外部模块局部配置仍带车体伤害，请先确认原生受击语义：' + key)
                for field, scalar in value.get('overrides', {}).items():
                    override = ET.Element(field);override.text = str(scalar)
                    _replace(entry, field, override)
                if value.get('armor_type') == 'spaced' and entry.find('vehicleDamageFactor') is None:
                    ET.SubElement(entry, 'vehicleDamageFactor').text = '0'
            else:
                entry.text = format(float(value), '.12g')
        _replace(node, 'armor', armor)
        if role in ('hull', 'turret'):
            keys = payload.get('primary_keys') or list(payload['armor'])
            previous_keys = (original_blocks[role].findtext('primaryArmor') or '').split()
            if len(previous_keys) == 3 and all(key in payload['armor'] for key in previous_keys):
                keys = previous_keys
            if not keys:
                raise ValueError('车体/炮塔装甲表为空：' + role)
            if len(keys) < 3:
                keys = [keys[0], keys[0], keys[-1]]
            primary = ET.Element('primaryArmor'); primary.text = ' '.join(keys[:3])
            _replace(node, 'primaryArmor', primary)
        logical = prefix + STEMS[role] + '.model'
        prior = (original_blocks[role].findtext('hitTester/collisionModelClient') or '').strip()
        owner_prefix = 'vehicles/%s/%s/' % (NATIONS[nation], name)
        prior_path = PurePosixPath(prior)
        if prior.startswith(owner_prefix) and prior_path.parent.name == 'collision_client' and '..' not in prior_path.parts:
            logical = str(prior_path.with_suffix('.model'))
        hit = node.find('hitTester')
        if hit is None:
            raise ValueError('主组件缺少hitTester：' + role)
        entry = ET.Element('collisionModelClient'); entry.text = logical
        _replace(hit, 'collisionModelClient', entry)
        reference = str(PurePosixPath(logical).with_suffix('.havok'))
        if reference.casefold() in {key.casefold() for key in private}:
            raise ValueError('四组件碰撞资源路径重复，需独立私有路径：' + reference)
        private[reference] = payload['raw']
        rows.append(dict(role=role, template_sha256=SHA(raw), template_origin=str(origin),
            logical_client=logical, resource=reference, sha256=SHA(payload['raw']),
            server_reference_preserved=node.findtext('hitTester/collisionModelServer'),
            input_triangles=len(inputs[role]['indices']), source_face_intents=inputs[role]['face_intents'],
            origin_vehicle_m=inputs[role]['origin_vehicle_m'], build=payload['manifest']))
    if _protected_xml(vehicle) != _protected_xml(candidate):
        raise ValueError('碰撞制作改动了非碰撞车辆字段。')
    derived = sum(face['resolution'].startswith('DERIVED') for row in inputs.values() for face in row['face_intents'])
    return dict(enabled=True, exportable=True, status='COMPLETE_CLIENT_THREE_BRANCH_GEOMETRY',
        vehicle_xml=candidate, private_files=private, components=rows,
        branches=['collision', 'physics', 'trigger'], all_roles_rebuilt=True,
        source_scene_unchanged=True, runtime_verified=False, game_tested=False,
        server_physics_synchronized=False, server_policy='original_explicit_references_retained_no_fabricated_payload',
        primaryArmor_policy='three existing keys; directional summary unverified',
        derived_module_faces=derived, derived_identity_is_user_explicit=False,
        full_resource_scaled=False, armor_changes=[], blocked_reasons=[])


def export_collision_package(scene, sources, base_package, output_path, *, vehicle_xml_resource=None,
                             templates=None, expected_base_sha256=None, geometry_recipe=None):
    """Repair a complete existing vehicle package in one output; never install it."""
    import zipfile
    from .native import parse_xml
    from .collision_package import build_collision_package
    base = Path(base_package).resolve()
    base_hash = SHA(base.read_bytes())
    if expected_base_sha256 and base_hash != expected_base_sha256:
        raise ValueError('原包哈希与指定基线不符。')
    with zipfile.ZipFile(base) as archive:
        definitions = [n for n in archive.namelist() if re.fullmatch(r'res/scripts/item_defs/vehicles/[^/]+/[^/]+\.xml', n)]
        requested = vehicle_xml_resource
        if requested and not requested.startswith('res/'):
            requested = 'res/' + requested
        if requested is None and len(definitions) != 1:
            raise ValueError('原包含多个车辆定义，请指定要修补的车辆XML。')
        resource = requested or definitions[0]
        if resource not in definitions:
            raise ValueError('待修补XML不是原包的车辆定义。')
        raw_xml = archive.read(resource)
    nation = PurePosixPath(resource).parent.name
    vehicle = parse_xml(raw_xml, item_defs=True)
    name = PurePosixPath(resource).stem
    if vehicle.tag != name:
        raise ValueError('车辆XML根标签与内部车名不一致。')
    prepared = prepare_complete_collision(scene, sources, nation, name, vehicle, templates=templates, geometry_recipe=geometry_recipe)
    xml = ET.tostring(prepared['vehicle_xml'], encoding='utf-8', xml_declaration=True)
    updates = dict(prepared['private_files']); updates[resource] = xml
    report = build_collision_package(base, updates, output_path, sources=sources,
        expected_base_sha256=expected_base_sha256 or base_hash,
        expected_member_sha256={resource: SHA(raw_xml)}, vehicle_xml_resource=resource)
    prepared = {k: v for k, v in prepared.items() if k not in ('vehicle_xml', 'private_files')}
    report['collision'] = prepared
    report['source_project_mutated'] = False
    report['runtime_evidence'] = dict(source='not_tested', passed=False, note='导出只完成离线验证，实机结果另行记录')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description='碰撞三分支完整替换并合入同车单包；只写新输出，不安装。')
    parser.add_argument('--project', required=True)
    parser.add_argument('--base-package', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--client-root', required=True)
    parser.add_argument('--version', default='2.3.1.2')
    parser.add_argument('--vehicle-xml')
    parser.add_argument('--geometry-recipe', help='四组件完整凸几何输入清单；或使用工程已绑定路径')
    parser.add_argument('--capture-from', action='append', default=[], metavar='ROLE=HAVOK', help='录入已制作三分支输入，四组件各一项；--output指向新的JSON清单')
    args = parser.parse_args(argv)
    from .core import Scene
    from .vehicles import ClientSources
    project = Path(args.project).resolve()
    project_hash = SHA(project.read_bytes())
    scene = Scene.load(project)
    sources = ClientSources(args.client_root, args.version)
    if args.capture_from:
        import zipfile
        from .native import parse_xml
        candidates = {}
        for item in args.capture_from:
            role, separator, source = item.partition('=')
            if not separator or role not in ROLES or role in candidates:
                raise ValueError('--capture-from需四个不重复的ROLE=HAVOK。')
            candidates[role] = source
        with zipfile.ZipFile(args.base_package) as archive:
            definitions = [n for n in archive.namelist() if re.fullmatch(r'res/scripts/item_defs/vehicles/[^/]+/[^/]+\.xml', n)]
            requested = args.vehicle_xml
            if requested and not requested.startswith('res/'):requested = 'res/' + requested
            if not requested and len(definitions) != 1:raise ValueError('录入物理输入时请指定车辆XML。')
            selected = requested or definitions[0]
            if selected not in definitions:raise ValueError('录入输入需要原包中的车辆XML。')
            vehicle = parse_xml(archive.read(selected), item_defs=True)
        with sources.batch():
            capture_geometry_recipe(scene, sources, vehicle, candidates, args.output)
        if SHA(project.read_bytes()) != project_hash:raise ValueError('工程文件在录入期间发生变化。')
        print(json.dumps(dict(recipe=str(Path(args.output).resolve()), project_sha256=project_hash, runtime_verified=False), ensure_ascii=False, indent=2))
        return
    destination = Path(args.output).resolve().with_suffix('.collision.json')
    if destination.exists():
        raise ValueError('诊断输出已存在：' + str(destination))
    with sources.batch():
        report = export_collision_package(scene, sources, args.base_package, args.output, vehicle_xml_resource=args.vehicle_xml, geometry_recipe=args.geometry_recipe)
    if SHA(project.read_bytes()) != project_hash:
        raise ValueError('工程文件在导出期间发生变化。')
    report['project'] = dict(path=str(project), sha256=project_hash, unchanged=True)
    destination = Path(args.output).resolve().with_suffix('.collision.json')
    if destination.exists():
        raise ValueError('诊断输出已存在：' + str(destination))
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(path=str(Path(args.output).resolve()), report=str(destination),
                         sha256=report.get('sha256'), installation=report.get('installation')), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
