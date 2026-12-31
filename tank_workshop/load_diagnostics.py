"""Read-only load-chain diagnostics and an optional Chinese PySide6 panel.

Public entry points:
    diagnose_export(Path(resource), vehicle_rel=None, *, sources=None,
                    runtime_feedback=None) -> list[Finding]
    diagnose_template(sources, vehicle_rel, *, runtime_feedback=None)
    diagnose_scene(scene)
    show_diagnostics(parent=None, *, scene=None, sources=None, resource=None,
                     vehicle_rel=None, runtime_feedback=None)

Only declared references are required. No deployment, game launch, asset repair,
or assertion of full game compatibility is performed. Geometry is checked from
raw byte offsets and actual triangle/UV differentials, not exporter/readback
agreement. ClientSources can supply inherited resources behind an export overlay.
"""
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
import json
import struct
import xml.etree.ElementTree as ET

import numpy as np
from .native import parse_xml, read_sections

STATUS_LABELS = {'pass': '通过', 'warning': '警告', 'fail': '失败', 'unverified': '未实机验证'}
KNOWN_RUNTIME_FEEDBACK = '用户已反馈本次新车可见、坐标正确，但材质/阴影异常；此反馈不是所有导出文件的实机认证。'


@dataclass(frozen=True)
class Finding:
    code: str
    status: str
    path: str
    reason: str
    remedy: str
    details: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in STATUS_LABELS:
            raise ValueError('未知诊断状态：' + self.status)

    @property
    def severity(self):
        return self.status

    @property
    def message(self):
        return self.reason

    def to_dict(self):
        return asdict(self)


def report_json(findings):
    """JSON includes explicit scope; pass means offline structural checks only."""
    return json.dumps({'schema': 'tank_workshop.load_diagnostics.v1',
                       'scope': '离线结构检查；通过不代表游戏全部通过',
                       'known_runtime_feedback': KNOWN_RUNTIME_FEEDBACK,
                       'findings': [f.to_dict() for f in findings]}, ensure_ascii=False, indent=2)


def report_text(findings):
    lines = ['新车加载诊断（通过仅表示该离线检查通过）', KNOWN_RUNTIME_FEEDBACK]
    for f in findings:
        lines.append(f'[{STATUS_LABELS[f.status]}] {f.code}\n路径：{f.path}\n原因：{f.reason}\n处理：{f.remedy}')
    return '\n\n'.join(lines)


def _runtime_findings(feedback, path):
    findings = [Finding('runtime.scope', 'unverified', str(path),
                        '本报告检查离线资源链；未验证本次文件在游戏中的完整加载、动态效果、材质与阴影。',
                        '以对应导出的实机截图/日志分别确认显示、坐标、材质和阴影。',
                        {'known_user_feedback': KNOWN_RUNTIME_FEEDBACK})]
    if feedback:
        # These are caller-supplied observations, never inferred from a successful parse.
        for key, label in (('visible', '模型可见'), ('coordinates_correct', '坐标正确')):
            if key in feedback:
                value = feedback[key]
                findings.append(Finding('runtime.' + key, 'warning' if value is not True else 'pass',
                                        str(path), f'用户反馈：{label}：' + ('是' if value is True else '待确认/异常'),
                                        '保留此反馈的导出版本与截图；它不证明其他渲染项目通过。',
                                        {'source': 'user_feedback', 'value': value}))
        if feedback.get('material_shadow_issue'):
            findings.append(Finding('runtime.material_shadow', 'warning', str(path),
                                    '用户反馈材质/阴影仍异常；模型可见与坐标正确不等于渲染正确。',
                                    '核查 N/T/B、UV 切线、ANM 通道、DDS/mipmap 与 shader，再按同一光照复测。',
                                    {'source': 'user_feedback'}))
    return findings


class _Resources:
    def __init__(self, root=None, sources=None):
        self.root = Path(root).resolve() if root is not None else None
        self.sources = sources

    @staticmethod
    def relative(rel):
        p = PurePosixPath(str(rel).replace('\\', '/').strip())
        if not str(rel).strip() or p.is_absolute() or '..' in p.parts or ':' in str(p):
            raise ValueError('资源引用必须为包内相对路径：' + str(rel))
        return str(p)

    def display(self, rel):
        return str(self.root / rel) if self.root else '客户端资源：' + rel

    def read(self, rel):
        rel = self.relative(rel)
        if self.root is not None:
            path = self.root / rel
            # Refuse to follow a resource symlink out of the selected diagnostic root.
            if not path.resolve().is_relative_to(self.root):
                raise ValueError('资源解析越出所选目录：' + str(path))
            if path.is_file():
                return path.read_bytes(), str(path)
        if self.sources is not None:
            result = self.sources.read(rel)
            if isinstance(result, tuple):
                return result[0], str(result[1]) + ' :: ' + rel
            return result, '客户端资源：' + rel
        raise FileNotFoundError(self.display(rel))


def _text(element, key):
    return (element.findtext(key) or '').strip()


def _suffix(ref, suffix):
    return ref if ref.endswith(suffix) else ref + suffix


def _dds(raw, path):
    out = []
    if len(raw) < 128 or raw[:4] != b'DDS ' or struct.unpack_from('<I', raw, 4)[0] != 124 or struct.unpack_from('<I', raw, 76)[0] != 32:
        return [Finding('texture.dds_header', 'fail', path, 'DDS 头缺失、截断或尺寸字段无效。', '重新导出完整 DDS 文件。')]
    height, width = struct.unpack_from('<II', raw, 12)
    mip = struct.unpack_from('<I', raw, 28)[0]
    flags = struct.unpack_from('<I', raw, 80)[0]
    fourcc = raw[84:88]
    bits = struct.unpack_from('<I', raw, 88)[0]
    if not width or not height or width > 65536 or height > 65536:
        return [Finding('texture.dds_size', 'fail', path, f'DDS 尺寸异常：{width}×{height}。', '检查 DDS 宽高字段并重新导出。')]
    max_mips = max(width, height).bit_length()
    if mip > max_mips:
        out.append(Finding('texture.dds_mip_count', 'fail', path, f'mipmap 声明 {mip} 超过尺寸允许的 {max_mips} 层。', '重新生成一致的 mipmap 链。'))
    offset = 128
    block = None
    description = ''
    if flags & 4:
        block = {b'DXT1': 8, b'ATI1': 8, b'BC4U': 8, b'DXT3': 16, b'DXT5': 16, b'ATI2': 16, b'BC5U': 16}.get(fourcc)
        description = fourcc.decode('ascii', errors='replace')
        if fourcc == b'DX10':
            if len(raw) < 148:
                return out + [Finding('texture.dds_header', 'fail', path, 'DX10 扩展头截断。', '重新导出 DDS。')]
            dxgi, dimension, misc, array, misc2 = struct.unpack_from('<5I', raw, 128)
            offset = 148
            block = {71: 8, 72: 8, 74: 16, 75: 16, 77: 16, 78: 16, 80: 8, 81: 8, 83: 16, 84: 16, 95: 16, 96: 16, 98: 16, 99: 16}.get(dxgi)
            description = f'DX10/DXGI={dxgi}'
            out.append(Finding('texture.dds_dx10', 'warning', path, f'{description}，需核对目标客户端 shader/纹理格式支持。', '与同版本已显示正确的车辆贴图格式比较，不凭扩展名判定兼容。'))
            if array != 1 or dimension != 3 or misc & 4:
                out.append(Finding('texture.dds_layout', 'warning', path, '检测到数组、立方体或非 2D DDS；仅检查基础头。', '核对该材质槽实际期望的纹理类型。'))
                return out
        if block is None:
            out.append(Finding('texture.dds_format', 'warning', path, '尚未验证的 DDS FourCC/格式：' + description, '对照目标客户端已工作的贴图格式。'))
    elif flags & 0x40 and bits in (24, 32):
        description = f'RGB{bits}（未压缩）'
        out.append(Finding('texture.dds_uncompressed', 'warning', path, description + '；存在文件不等于 ANM 通道和 shader 匹配。', '对照 AM/ANM/GMM/AO 通道配置；需要时生成目标格式压缩纹理。'))
    else:
        out.append(Finding('texture.dds_format', 'warning', path, f'未覆盖的 DDS 像素格式 flags={flags:#x}, bits={bits}。', '用目标客户端已支持的格式重新导出或人工验证。'))
    levels = min(max(mip, 1), max_mips)
    expected = 0
    if block is not None or (not flags & 4 and flags & 0x40 and bits in (24, 32)):
        for level in range(levels):
            w, h = max(1, width >> level), max(1, height >> level)
            expected += ((w + 3) // 4) * ((h + 3) // 4) * block if block else ((w * bits + 7) // 8) * h
        if len(raw) - offset < expected:
            out.append(Finding('texture.dds_length', 'fail', path, f'DDS 像素数据截断：至少需 {expected} 字节，实际 {len(raw) - offset}。', '重新生成完整数据与 mipmap 链；不要只改头中的层数。'))
        else:
            out.append(Finding('texture.dds_length', 'pass', path, f'{width}×{height}，{description}，像素数据覆盖声明层数。', '继续核对材质通道与实机阴影。'))
    if max_mips > 1 and mip < max_mips:
        out.append(Finding('texture.dds_mipmaps', 'warning', path, f'mipmap 层数 {mip or 1}/{max_mips}；远处纹理/高光可能闪烁。', '为对应颜色/法线通道正确过滤并生成完整 mipmap 链，保留 ANM 打包约定。'))
    return out


def _geometry(vertices, indices, path):
    """Independent byte-layout/triangle check. Never calls decode_static/writer."""
    out = []
    def add(code, status, reason, remedy, **details):
        out.append(Finding('geometry.' + code, status, path, reason, remedy, details))
    if len(vertices) < 136 or len(indices) < 72:
        add('header', 'fail', '顶点/索引头截断。', '重新导出 processed 几何。')
        return out, None
    kind = vertices[:64].split(b'\0', 1)[0]
    decl = vertices[68:132].split(b'\0', 1)[0]
    if kind == b'BPVTxyznuvtb' and decl != b'set3/xyznuvtbpc':
        add('declaration', 'fail', f'BPVTxyznuvtb processed 声明不匹配：{decl!r}。', '使用已核实的 set3/xyznuvtbpc 声明及对应的 32 字节布局。')
        return out, None
    if kind != b'BPVTxyznuvtb':
        add('declaration', 'warning', f'未覆盖的静态声明：{kind!r} / {decl!r}。', '按该声明的真实布局核对；此处不把原生蒙皮格式误判为必需静态格式。')
        return out, None
    count = struct.unpack_from('<I', vertices, 132)[0]
    if not count or len(vertices) != 136 + count * 32:
        add('vertex_length', 'fail', f'BPVT 声明 {count} 顶点，段长 {len(vertices)}，期望 {136 + count * 32}。', '核对 136 字节头与 32 字节顶点步长。')
        return out, None
    ikind = indices[:64].split(b'\0', 1)[0]
    if ikind not in (b'list', b'list32'):
        add('index_format', 'warning', f'未覆盖的索引格式：{ikind!r}。', '按原生声明核对，静态导出应使用 list/list32。')
        return out, None
    icount, groups = struct.unpack_from('<II', indices, 64)
    stride = 2 if ikind == b'list' else 4
    expected = 72 + icount * stride + groups * 16
    if not icount or icount % 3 or len(indices) != expected:
        add('index_length', 'fail', f'索引数 {icount}、组数 {groups} 与段长 {len(indices)} 不匹配（期望 {expected}）。', '核对三角形索引数量、16/32 位步长与 16 字节组表。')
        return out, None
    idx = np.frombuffer(indices, dtype='<u2' if stride == 2 else '<u4', count=icount, offset=72).astype(np.int64)
    if idx.max() >= count:
        add('index_range', 'fail', f'索引最大值 {int(idx.max())} 超出 {count} 顶点。', '修正索引重映射后重新导出。')
        return out, None
    group_info = []
    for i in range(groups):
        first, triangles, first_v, n_v = struct.unpack_from('<4I', indices, 72 + icount * stride + i * 16)
        group_info.append((first, triangles, first_v, n_v))
        if first % 3 or first + triangles * 3 > icount or first_v + n_v > count:
            add('group_range', 'fail', f'材质组 {i} 起点或范围越界：{group_info[-1]}。', '修正 primitiveGroup 的索引与顶点范围。')
        elif triangles and (idx[first:first + triangles * 3].min() < first_v or idx[first:first + triangles * 3].max() >= first_v + n_v):
            add('group_vertices', 'fail', f'材质组 {i} 实际索引超出声明的顶点区间。', '重算组的 firstVertex/vertexCount。')
    # Explicit little-endian offsets: XYZ=0, N=12, UV=16, T=24, B=28.
    records = np.frombuffer(vertices, dtype=np.uint8, offset=136).reshape(count, 32)
    p = records[:, :12].copy().view('<f4').reshape(count, 3).astype(np.float64)
    uv = records[:, 16:24].copy().view('<f4').reshape(count, 2).astype(np.float64)
    if not np.isfinite(p).all() or not np.isfinite(uv).all():
        add('finite', 'fail', '位置或 UV 含 NaN/Inf。', '清理非有限数后重新导出。')
        return out, None
    basis = []
    for name, offset in (('N', 12), ('T', 24), ('B', 28)):
        packed = records[:, offset:offset + 3].astype(np.float64)
        values = (packed - 127 - (packed > 127)) / 127
        lengths = np.linalg.norm(values, axis=1)
        bad = (np.abs(lengths - 1) > .12)
        if np.any(bad):
            add('basis_encoding', 'warning', f'{name} 有 {int(bad.sum())}/{count} 个向量偏离单位长度；可能误用 signed snorm 而非引擎偏置编码。',
                '核对逐字节编码：-1→0，0→127，+1→255；重新计算 N/T/B，不以 writer-reader 一致替代检查。', vector=name, max_length_error=float(np.max(np.abs(lengths - 1))))
        basis.append(values / np.maximum(lengths[:, None], 1e-12))
    n, t, b = basis
    orth = np.maximum.reduce([np.abs(np.sum(n * t, axis=1)), np.abs(np.sum(n * b, axis=1)), np.abs(np.sum(t * b, axis=1))])
    if (orth > .12).any():
        add('basis_orthogonal', 'warning', f'{int((orth > .12).sum())}/{count} 个顶点 N/T/B 非正交。', '按真实面与 UV 重建切线基，检查负缩放及法线通道。')
    # Export contract stores the reversed engine winding. Undo only that explicit
    # winding, then derive face normals and UV gradients directly from positions.
    tri = idx.reshape(-1, 3)[:, ::-1]
    a, c, d = p[tri[:, 0]], p[tri[:, 1]], p[tri[:, 2]]
    e1, e2 = c - a, d - a
    face = np.cross(e1, e2)
    area = np.linalg.norm(face, axis=1)
    valid = area > 1e-12
    if (~valid).any():
        add('degenerate', 'warning', f'{int((~valid).sum())} 个零面积三角形。', '删除退化面并检查顶点合并。')
    if valid.any():
        face_n = face[valid] / area[valid, None]
        avg_n = n[tri[valid]].sum(axis=1)
        avg_n /= np.maximum(np.linalg.norm(avg_n, axis=1, keepdims=True), 1e-12)
        alignment = np.sum(face_n * avg_n, axis=1)
        reversed_faces = alignment < -.25
        grazing = np.abs(alignment) < .15
        if reversed_faces.any() or grazing.any():
            add('face_normals', 'warning', f'独立面检验：{int(reversed_faces.sum())} 面法线反向，{int(grazing.sum())} 面法线近切面。',
                '核对模型实际面的绕序、导出反绕序约定、负缩放和顶点法线；平滑法线须结合折角判读。', minimum_dot=float(alignment.min()), winding='BPVT 静态导出反绕序约定')
        duv1 = uv[tri[:, 1]] - uv[tri[:, 0]]
        duv2 = uv[tri[:, 2]] - uv[tri[:, 0]]
        det = duv1[:, 0] * duv2[:, 1] - duv1[:, 1] * duv2[:, 0]
        good_uv = valid & (np.abs(det) > 1e-12)
        if (valid & ~good_uv).any():
            add('uv_degenerate', 'warning', f'{int((valid & ~good_uv).sum())} 个有效面 UV 退化，无法独立核对切线。', '展开非零面积 UV；常量贴图也应保留有效切线基。')
        if good_uv.any():
            gt = (e1[good_uv] * duv2[good_uv, 1, None] - e2[good_uv] * duv1[good_uv, 1, None]) / det[good_uv, None]
            gb = (e2[good_uv] * duv1[good_uv, 0, None] - e1[good_uv] * duv2[good_uv, 0, None]) / det[good_uv, None]
            avg_t = t[tri[good_uv]].sum(axis=1); avg_b = b[tri[good_uv]].sum(axis=1)
            for label, derived, actual in (('T', gt, avg_t), ('B', gb, avg_b)):
                derived /= np.maximum(np.linalg.norm(derived, axis=1, keepdims=True), 1e-12)
                actual /= np.maximum(np.linalg.norm(actual, axis=1, keepdims=True), 1e-12)
                agreement = np.sum(derived * actual, axis=1)
                bad = agreement < .25
                if bad.any():
                    add('uv_basis', 'warning', f'独立 UV 微分检验：{label} 在 {int(bad.sum())}/{len(bad)} 面与实际 UV 方向不一致。',
                        '按 UV 微分重建切线，核对镜像 UV 的手性及负缩放；平滑/分裂顶点边界需人工复核。', vector=label, minimum_dot=float(agreement.min()))
    if not any(f.status in ('fail', 'warning') for f in out):
        add('independent', 'pass', f'BPVT 声明/长度、索引/组范围及 {len(tri)} 面的 N/T/B、实际面与 UV 微分检查通过。',
            '此处仅验证离线几何；继续核对 DDS 通道、shader 与实机阴影。')
    return out, {'bytes': count * 32 + icount * stride, 'groups': groups, 'vertices': count, 'triangles': len(tri)}


class _Diagnostic:
    def __init__(self, resources):
        self.resources = resources
        self.findings = []
        self.visuals = {}
        self.textures = set()

    def add(self, code, status, path, reason, remedy, **details):
        self.findings.append(Finding(code, status, str(path), reason, remedy, details))

    def xml(self, rel):
        try:
            raw, origin = self.resources.read(rel)
            root = parse_xml(raw, item_defs=rel.startswith('scripts/item_defs/'))
            if rel.endswith('.visual_processed') and raw.startswith(b'\x45\x4e\xa1\x62'):
                # The packed XML reader prefixes textual BLOB values with ^ for display.
                for geometry in root.findall('.//renderSet/geometry'):
                    for tag in ('vertices', 'primitive'):
                        reference = geometry.find(tag)
                        if reference is not None and (reference.text or '').startswith('^'):
                            reference.text = reference.text[1:]
            self.add('resource.xml', 'pass', origin, '声明的 XML 资源存在且可解析。', '继续检查其下游引用。')
            return root, origin
        except (OSError, ValueError, ET.ParseError) as exc:
            self.add('resource.xml', 'fail', self.resources.display(str(rel)), str(exc), '补齐该资源或修正引用；继承原车资源时提供客户端数据源以解析。')
            return None, self.resources.display(str(rel))

    def model(self, rel):
        if rel in self.visuals:
            return self.visuals[rel]
        self.visuals[rel] = None
        model, model_path = self.xml(rel)
        if model is None:
            return None
        ref = _text(model, 'nodefullVisual') or _text(model, 'nodelessVisual')
        if not ref:
            self.add('model.visual_reference', 'fail', model_path, 'model 未声明 nodefullVisual/nodelessVisual。', '写入实际 visual 的资源相对路径。')
            return None
        # Both explicit processed suffixes and unsuffixed engine paths are accepted.
        visual_rel = _suffix(ref, '.visual_processed')
        visual, visual_path = self.xml(visual_rel)
        if visual is None:
            return None
        nodes = {(_text(n, 'identifier')) for root in visual.findall('node') for n in root.iter('node') if _text(n, 'identifier')}
        identifiers = [_text(m, 'identifier') for m in visual.findall('.//primitiveGroup/material') if _text(m, 'identifier')]
        info = {'nodes': nodes, 'materials': set(identifiers), 'path': visual_path}
        self.visuals[rel] = info
        for render in visual.findall('renderSet'):
            for n in render.findall('node'):
                name = (n.text or '').strip()
                if name and name not in nodes:
                    self.add('visual.render_node', 'fail', visual_path, 'renderSet 引用不存在的节点：' + name, '补回真实层级节点或修正 renderSet/node。')
        for element in visual.findall('.//Texture'):
            texture = (element.text or '').strip()
            if not texture or texture in self.textures:
                continue
            self.textures.add(texture)
            try:
                raw, origin = self.resources.read(texture)
                self.add('resource.texture', 'pass', origin, '材质声明的纹理存在。', '继续检查格式、mipmap 与通道。')
                if texture.lower().endswith('.dds'):
                    self.findings.extend(_dds(raw, origin))
                else:
                    self.add('texture.format', 'warning', origin, '纹理存在，但未检查此非 DDS 格式的客户端兼容性。', '对照同版本原车材质与处理后纹理格式。')
            except (OSError, ValueError) as exc:
                self.add('resource.texture', 'fail', self.resources.display(texture), f'visual={visual_path} 引用纹理缺失或路径无效：{exc}', '补齐此贴图，或修改 material/property/Texture 指向实际资源。')
        primitive_ref = _text(visual, 'primitivesName')
        primitive_rel = _suffix(primitive_ref, '.primitives_processed') if primitive_ref else visual_rel.removesuffix('.visual_processed') + '.primitives_processed'
        try:
            raw, primitive_path = self.resources.read(primitive_rel)
            sections = read_sections(raw)
            self.add('resource.primitives', 'pass', primitive_path, f'primitives 容器段表完整，含 {len(sections)} 段。', '继续核对 processed 声明及实际几何。')
        except (OSError, ValueError, UnicodeError, struct.error) as exc:
            self.add('resource.primitives', 'fail', self.resources.display(primitive_rel), str(exc), '补齐 primitives 并修复段表/数据长度。')
            return info
        checked = {}; payloads = {}; all_supported = True
        for geometry in visual.findall('.//renderSet/geometry'):
            vref, iref = _text(geometry, 'vertices'), _text(geometry, 'primitive')
            key = (vref, iref)
            if vref not in sections or iref not in sections:
                self.add('visual.geometry_reference', 'fail', visual_path, f'几何段缺失：vertices={vref}, primitive={iref}；容器={primitive_path}', '修正 visual 段名或补齐对应 primitives 段。')
                all_supported = False
                continue
            if key not in checked:
                rows, meta = _geometry(sections[vref], sections[iref], primitive_path + f' :: {vref} / {iref}')
                self.findings.extend(rows); checked[key] = meta
                if meta is not None:
                    payloads[('v', vref)] = meta['vertices'] * 32
                    ikind = sections[iref][:64].split(b'\0', 1)[0]
                    payloads[('i', iref)] = meta['triangles'] * 3 * (2 if ikind == b'list' else 4)
                else:
                    all_supported = False
            meta = checked[key]
            if meta is not None:
                for group in geometry.findall('primitiveGroup'):
                    try:
                        number = int((group.text or '').strip())
                        if not 0 <= number < meta['groups']:
                            raise ValueError('组号越界')
                    except ValueError:
                        self.add('visual.primitive_group', 'fail', visual_path, 'primitiveGroup 编号无效：' + repr(group.text), '对齐索引段中实际存在的材质组。')
        if not checked:
            self.add('visual.geometry_empty', 'warning', visual_path, '没有可独立检验的 renderSet/geometry。', '确认这是预期的空节点/原生特殊格式，而不是漏写网格。')
        size = _text(visual, 'geometrySize')
        if size and all_supported and checked:
            try:
                actual = sum(payloads.values())
                if int(size) != actual:
                    self.add('visual.geometry_size', 'fail', visual_path, f'geometrySize={size}，实际顶点与索引有效载荷={actual}（不含头/组表）。', '按被引用的唯一几何段重算 geometrySize。')
                else:
                    self.add('visual.geometry_size', 'pass', visual_path, f'geometrySize={actual} 与真实有效载荷一致。', '继续核查 shader 与实机渲染。')
            except ValueError:
                self.add('visual.geometry_size', 'fail', visual_path, 'geometrySize 不是有效整数：' + size, '填入真实有效载荷字节数。')
        elif not size:
            self.add('visual.geometry_size', 'warning', visual_path, '未声明 geometrySize；本检查不臆定所有原生 visual 均必须包含该项。', '新导出可对照本项目导出格式写入实际有效载荷字节数。')
        return info

    def definition(self, vehicle_rel):
        root, path = self.xml(vehicle_rel)
        if root is None:
            return
        from .gun_export_checks import check_vehicle_guns, loose_registry_path
        self.findings.extend(check_vehicle_guns(self.resources.read, vehicle_rel,
                             loose_registry=loose_registry_path(self.resources.sources)))
        # Only components actually containing declared visual models are checked.
        # HitTester/collision models and unconfigured optional nodes are not guessed.
        components = [e for e in root.iter() if e.find('models') is not None]
        if not components:
            self.add('vehicle.models', 'warning', path, '车辆定义未发现内联 models；可能沿用 shared 组件。', '用客户端合并后的组件定义核对；不猜测必填字段。')
        for component in components:
            models = component.find('models')
            infos = []
            for state in models:
                ref = (state.text or '').strip()
                if ref.endswith('.model'):
                    info = self.model(ref)
                    # Wheel/exhaust animation references belong to the live visual.
                    # Destroyed/exploded assets are checked for existence/geometry,
                    # without inventing a requirement to animate their wheel bones.
                    if state.tag == 'undamaged' and info is not None and all(i['path'] != info['path'] for i in infos):
                        infos.append(info)
            node_refs = []
            for key in ('drivingWheels', 'wheels/drivingWheels', 'exhaust/nodes'):
                node_refs += [(key, name) for name in _text(component, key).split()]
            for key in ('wheels/wheel/name', './/wheelName', 'trackNodes/node/name'):
                if key.startswith('trackNodes') and _text(component, 'trackNodes/enable').lower() in ('false', '0'):
                    continue
                node_refs += [(key, (e.text or '').strip()) for e in component.findall(key) if (e.text or '').strip()]
            for key in ('wheels/group', 'groundNodes/group'):
                for group in component.findall(key):
                    template = _text(group, 'template')
                    if not template:
                        continue
                    try:
                        first, count = int(_text(group, 'startIndex')), int(_text(group, 'count'))
                        if first < 0 or not 0 <= count <= 4096:
                            raise ValueError('展开范围超界')
                        node_refs.extend((key, template + str(i)) for i in range(first, first + count))
                    except ValueError:
                        self.add('vehicle.node_group', 'fail', path + ' :: ' + component.tag + '/' + key, '轮骨/地面节点组的 startIndex/count 无效。', '修正展开索引，按真实 visual 节点核对。')
            material_refs = [(e.tag, (e.text or '').strip()) for key in ('tracks', 'physicalTracks') for holder in component.findall(key) for e in holder.iter() if e.tag in ('leftMaterial', 'rightMaterial', 'material', 'materialName') and not len(e) and (e.text or '').strip()]
            for info in infos:
                for key, name in sorted(set(node_refs)):
                    self.add('vehicle.node_reference', 'pass' if name in info['nodes'] else 'fail',
                             path + ' :: ' + component.tag + '/' + key,
                             f'引用 {name} ' + ('存在于 ' if name in info['nodes'] else '未在 visual 层级节点中找到：') + info['path'],
                             '保留已证宿主的真实节点及对应变换；不要只添加同名 renderSet 引用。', target_visual=info['path'], node=name)
                for key, name in sorted(set(material_refs)):
                    self.add('vehicle.track_material', 'pass' if name in info['materials'] else 'fail',
                             path + ' :: ' + component.tag + '/' + key,
                             f'履带配置引用材质 {name} ' + ('存在于 ' if name in info['materials'] else '在 visual 中悬空：') + info['path'],
                             '无履带的静态输出应移除未导出的可选 tracks/physicalTracks 配置；有履带则导出左右真实材质。', target_visual=info['path'], material=name)


def diagnose_export(resource, vehicle_rel=None, *, sources=None, runtime_feedback=None):
    """Diagnose a resource root (Path accepted), optionally overlay ClientSources.

    vehicle_rel is relative to resource, e.g. scripts/item_defs/vehicles/uk/X.xml.
    If omitted, discover vehicle XMLs (excluding registries/list) and loose models.
    No files are modified. A report always contains runtime.scope=unverified.
    """
    resources = _Resources(resource, sources)
    diagnostic = _Diagnostic(resources)
    if not resources.root.is_dir():
        diagnostic.add('resource.root', 'fail', resources.root, '资源目录不存在。', '选择导出后的 staging/res 或实际 resource 目录。')
    else:
        if vehicle_rel:
            diagnostic.definition(str(vehicle_rel))
        else:
            base = resources.root / 'scripts/item_defs/vehicles'
            for path in sorted(base.glob('*/*.xml')):
                if path.name not in ('list.xml', 'shells.xml'):
                    diagnostic.definition(path.relative_to(resources.root).as_posix())
            for path in sorted(resources.root.rglob('*.model')):
                diagnostic.model(path.relative_to(resources.root).as_posix())
        if not diagnostic.findings:
            diagnostic.add('resource.empty', 'warning', resources.root, '目录中未发现车辆定义或 model。', '确认选择的是资源根目录，而不是 wotmod/输出目录的上级。')
    return diagnostic.findings + _runtime_findings(runtime_feedback, resources.root)


def diagnose_template(sources, vehicle_rel, *, runtime_feedback=None):
    """Read-only template diagnostic using the existing ClientSources protocol."""
    diagnostic = _Diagnostic(_Resources(sources=sources))
    if not vehicle_rel:
        diagnostic.add('vehicle.selection', 'warning', '客户端模板', '尚未指定车辆定义资源路径。', '填写 scripts/item_defs/vehicles/国家/内部名.xml。')
    else:
        diagnostic.definition(str(vehicle_rel))
    return diagnostic.findings + _runtime_findings(runtime_feedback, str(vehicle_rel or '客户端模板'))


def diagnose_scene(scene):
    """Scene preflight; never mistakes preview success for processed/game success."""
    out = []
    if scene is None:
        return [Finding('scene.selection', 'warning', 'scene', '没有提供当前场景。', '由主窗口传入 scene。')]
    try:
        from .assembly_export import component_plan
        plan = component_plan(scene)
        out.append(Finding('scene.components', 'pass', 'scene', f"组件/炮口归属检查通过，{len(plan['barrels'])} 门火炮。", '导出后继续检查资源链与实机显示。'))
    except (ValueError, KeyError, TypeError, np.linalg.LinAlgError) as exc:
        out.append(Finding('scene.components', 'fail', 'scene', str(exc), '按提示修正主组件、轴心、层级与炮口归属。'))
    for node in scene.nodes.values():
        if not node.mesh_id:
            continue
        mesh = scene.meshes.get(node.mesh_id)
        path = 'scene/' + node.name
        if mesh is None:
            out.append(Finding('scene.mesh', 'fail', path, '对象引用的网格不存在：' + str(node.mesh_id), '重新绑定有效网格。'))
            continue
        p, idx, uv, normals = map(np.asarray, (mesh.positions, mesh.indices, mesh.uvs, mesh.normals))
        valid = p.ndim == 2 and p.shape[1:] == (3,) and len(p) > 0 and idx.ndim == 2 and idx.shape[1:] == (3,) and len(idx) > 0
        valid = valid and np.issubdtype(idx.dtype, np.integer) and idx.min() >= 0 and idx.max() < len(p)
        valid = valid and uv.shape == (len(p), 2) and normals.shape == p.shape
        valid = valid and all(np.isfinite(a).all() for a in (p, uv, normals))
        out.append(Finding('scene.geometry', 'pass' if valid else 'fail', path, '网格数组/索引/有限数检查' + ('通过。' if valid else '失败。'), '导出后的 N/T/B 编码和实际面检验在资源目录页完成。'))
        for slot, ref in node.settings.get('material_maps', {}).items():
            if ref:
                source = Path(ref)
                out.append(Finding('scene.texture', 'pass' if source.is_file() else 'fail', str(source), f'{node.name} 材质槽 {slot} 的源贴图' + ('存在。' if source.is_file() else '缺失。'), '重新指定源贴图后再导出。'))
    return out + _runtime_findings(None, 'scene')


# Qt is optional for algorithm consumers and headless fixtures.
try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog,
        QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
        QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)
except ImportError:
    QDialog = None


if QDialog is not None:
    class LoadDiagnosticsDialog(QDialog):
        def __init__(self, parent=None, *, scene=None, sources=None, resource=None,
                     vehicle_rel=None, runtime_feedback=None):
            super().__init__(parent)
            self.scene, self.sources = scene, sources
            self.runtime_feedback = runtime_feedback
            self.findings = []
            self.setWindowTitle('新车加载诊断 · 资源链与渲染分项')
            self.resize(1160, 780)
            layout = QVBoxLayout(self)
            note = QLabel(KNOWN_RUNTIME_FEEDBACK + '\n离线结构通过不代表游戏全部通过；本面板只读取资源。')
            note.setWordWrap(True); layout.addWidget(note)
            form = QFormLayout()
            self.target = QComboBox()
            for label, key in (('当前场景', 'scene'), ('客户端模板（只读）', 'template'), ('最后导出 / resource 目录', 'export')):
                self.target.addItem(label, key)
            self.target.setCurrentIndex(2 if resource is not None else 1 if sources is not None else 0)
            form.addRow('诊断对象', self.target)
            row = QHBoxLayout(); self.resource_edit = QLineEdit(str(resource or ''))
            choose = QPushButton('选择资源目录'); choose.clicked.connect(self.choose_resource)
            row.addWidget(self.resource_edit); row.addWidget(choose); form.addRow('资源根目录', row)
            self.vehicle_edit = QLineEdit(str(vehicle_rel or ''))
            self.vehicle_edit.setPlaceholderText('scripts/item_defs/vehicles/uk/内部名.xml（导出目录可留空自动发现）')
            form.addRow('车辆定义相对路径', self.vehicle_edit)
            layout.addLayout(form)
            controls = QHBoxLayout(); self.filter = QComboBox()
            self.filter.addItem('全部状态', '')
            for code, label in STATUS_LABELS.items():
                self.filter.addItem(label, code)
            self.search = QLineEdit(); self.search.setPlaceholderText('筛选路径、原因、处理方法或检查编号')
            run = QPushButton('重新诊断'); run.clicked.connect(self.run_diagnostics)
            controls.addWidget(self.filter); controls.addWidget(self.search, 1); controls.addWidget(run)
            layout.addLayout(controls)
            self.summary = QLabel(); layout.addWidget(self.summary)
            split = QSplitter(Qt.Orientation.Vertical)
            self.tree = QTreeWidget(); self.tree.setColumnCount(4)
            self.tree.setHeaderLabels(['状态', '检查编号', '资源路径 / XML 引用', '原因'])
            self.tree.setWordWrap(True); self.tree.setColumnWidth(0, 90); self.tree.setColumnWidth(1, 190); self.tree.setColumnWidth(2, 390)
            self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            split.addWidget(self.tree)
            self.details = QPlainTextEdit(); self.details.setReadOnly(True); split.addWidget(self.details)
            split.setSizes([420, 180]); layout.addWidget(split, 1)
            bottom = QHBoxLayout()
            copy = QPushButton('复制完整报告'); copy.clicked.connect(self.copy_report)
            save = QPushButton('保存 JSON'); save.clicked.connect(self.save_json)
            close = QPushButton('关闭'); close.clicked.connect(self.accept)
            bottom.addWidget(copy); bottom.addWidget(save); bottom.addStretch(); bottom.addWidget(close); layout.addLayout(bottom)
            self.filter.currentIndexChanged.connect(self.apply_filter)
            self.search.textChanged.connect(self.apply_filter)
            self.tree.currentItemChanged.connect(self.show_detail)
            self.run_diagnostics()

        def choose_resource(self):
            path = QFileDialog.getExistingDirectory(self, '选择 staging/res 或实际 resource 目录', self.resource_edit.text())
            if path:
                self.resource_edit.setText(path); self.target.setCurrentIndex(2)

        def run_diagnostics(self):
            try:
                mode = self.target.currentData()
                vehicle = self.vehicle_edit.text().strip() or None
                if mode == 'scene':
                    self.findings = diagnose_scene(self.scene)
                elif mode == 'template':
                    if self.sources is None:
                        self.findings = [Finding('client.selection', 'warning', '客户端模板', '主窗口尚未提供 ClientSources。', '传入 sources=ClientSources(root, version)，保持只读。')]
                    else:
                        self.findings = diagnose_template(self.sources, vehicle, runtime_feedback=self.runtime_feedback)
                elif not self.resource_edit.text().strip():
                    self.findings = [Finding('resource.selection', 'warning', 'resource', '尚未选择导出的资源目录。', '选择实际 staging/res 或传入 Path(resource)。')]
                else:
                    self.findings = diagnose_export(Path(self.resource_edit.text().strip()), vehicle, sources=self.sources, runtime_feedback=self.runtime_feedback)
            except Exception as exc:
                # GUI remains usable if a malformed external resource/provider fails.
                self.findings = [Finding('diagnostic.error', 'fail', self.resource_edit.text() or 'scene', f'{type(exc).__name__}: {exc}', '核对输入资源及客户端版本；复制报告保留错误。')]
            counts = {key: sum(f.status == key for f in self.findings) for key in STATUS_LABELS}
            self.summary.setText('；'.join(STATUS_LABELS[k] + ' ' + str(n) for k, n in counts.items()) + '。通过仅表示对应离线项通过。')
            self.apply_filter()

        def apply_filter(self, *_):
            self.tree.clear()
            status, query = self.filter.currentData(), self.search.text().strip().casefold()
            for f in self.findings:
                if status and f.status != status:
                    continue
                if query and query not in ' '.join((f.path, f.reason, f.remedy, f.code)).casefold():
                    continue
                item = QTreeWidgetItem([STATUS_LABELS[f.status], f.code, f.path, f.reason])
                item.setData(0, Qt.ItemDataRole.UserRole, f)
                for column in range(4):
                    item.setToolTip(column, f'路径：{f.path}\n原因：{f.reason}\n处理：{f.remedy}')
                self.tree.addTopLevelItem(item)
            if self.tree.topLevelItemCount():
                self.tree.setCurrentItem(self.tree.topLevelItem(0))
            else:
                self.details.setPlainText('当前筛选没有结果。')

        def show_detail(self, item, _previous=None):
            if item is None:
                return
            f = item.data(0, Qt.ItemDataRole.UserRole)
            self.details.setPlainText(report_text([f]) + ('\n\n数据：\n' + json.dumps(f.details, ensure_ascii=False, indent=2) if f.details else ''))

        def copy_report(self):
            QApplication.clipboard().setText(report_text(self.findings))

        def save_json(self):
            path, _ = QFileDialog.getSaveFileName(self, '保存诊断 JSON', 'load_diagnostics.json', 'JSON (*.json)')
            if path:
                try:
                    Path(path).write_text(report_json(self.findings), encoding='utf-8')
                except OSError as exc:
                    QMessageBox.warning(self, '保存失败', str(exc))
else:
    class LoadDiagnosticsDialog:
        def __init__(self, *args, **kwargs):
            raise RuntimeError('诊断算法可独立使用；GUI 面板需要安装 PySide6。')


def show_diagnostics(parent=None, *, scene=None, sources=None, resource=None,
                     vehicle_rel=None, runtime_feedback=None):
    """Open a non-blocking dialog; retain ownership on parent and return the dialog.

    Example: show_diagnostics(self, scene=self.scene, sources=client_sources,
        resource=Path(last_resource), vehicle_rel='scripts/item_defs/vehicles/uk/X.xml',
        runtime_feedback={'visible': True, 'coordinates_correct': True,
                          'material_shadow_issue': True})
    """
    dialog = LoadDiagnosticsDialog(parent, scene=scene, sources=sources, resource=resource,
                                   vehicle_rel=vehicle_rel, runtime_feedback=runtime_feedback)
    if parent is not None:
        parent._load_diagnostics_dialog = dialog
    dialog.show()
    return dialog
