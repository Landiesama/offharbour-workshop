#!/usr/bin/env python3
"""Extract Chinese UI source strings and build tank_workshop/translations.json.

The extraction walks every Python module in tank_workshop (except i18n.py), collects
Chinese string literals and dynamic string templates (f-strings, ``%`` and
``str.format`` templates), then translates them with Microsoft's public Edge
translation endpoint.  Curated translations already present in i18n.py always win.

Use ``--extract-only`` for an offline inventory.  The normal run rewrites
tank_workshop/translations.json and a diagnostic report next to it.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import string
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / 'tank_workshop'
DEFAULT_OUT = PKG / 'translations.json'
DEFAULT_REPORT = ROOT / 'artifacts' / 'translations_build_report.json'
MANUAL_OVERRIDES = ROOT / 'tools' / 'manual_translations.json'
LANGS = ('en', 'ru', 'fr')
CJK_RE = re.compile(r'[\u4e00-\u9fff]')
PERCENT_RE = re.compile(
    r'%(?:\([^)]+\))?[#0\- +]*(?:\d+|\*)?(?:\.\d+|\.\*)?[hlL]?([diouxXeEfFgGcrsa%])')
P_TOKEN_RE = re.compile(r'⟦P(\d+)⟧')
T_TOKEN_RE = re.compile(r'⟦T(\d+)⟧')
EDGE_URL = 'https://edge.microsoft.com/translate/translatetext'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0 Safari/537.36')

# Domain terminology.  Longest terms are protected first, so shorter words
# inside longer phrases are handled correctly.  English strings always get
# token protection; Russian/French get it only for noun-like labels where
# case agreement is not at risk.
GLOSSARY_ROWS = [
    ('前置模组', 'Prerequisite mods', 'Обязательные моды', 'Mods prérequis'),
    ('前置检查', 'Prerequisite check', 'Проверка зависимостей', 'Vérification des prérequis'),
    ('火炮装填时间', 'Gun reload time', 'Время перезарядки орудия', 'Temps de rechargement du canon'),
    ('主炮装填时间', 'Main gun reload time', 'Время перезарядки основного орудия', 'Temps de rechargement du canon principal'),
    ('炮塔射界', 'Turret traverse limits', 'Сектор обстрела башни', 'Limites de traversée de la tourelle'),
    ('炮塔站', 'Turret station', 'Башенная позиция', 'Poste de tourelle'),
    ('偏航组件', 'Yaw component', 'Компонент рыскания', 'Composant de lacet'),
    ('炮耳组件', 'Trunnion component', 'Компонент цапфы', 'Composant de tourillon'),
    ('外部模块', 'External module', 'Внешний модуль', 'Module externe'),
    ('间隙装甲', 'Spaced armor', 'Разнесённая броня', 'Blindage espacé'),
    ('滚阻', 'Rolling resistance', 'Сопротивление качению', 'Résistance au roulement'),
    ('极速', 'Top speed', 'Максимальная скорость', 'Vitesse maximale'),
    ('中间物', 'Intermediate files', 'Промежуточные файлы', 'Fichiers intermédiaires'),
    ('俯角', 'Depression angle', 'Угол склонения', 'Angle de dépression'),
    ('仰角', 'Elevation angle', 'Угол возвышения', "Angle d'élévation"),
    ('长装填', 'Full reload', 'Долгая перезарядка', 'Rechargement long'),
    ('射速', 'Rate of fire', 'Скорострельность', 'Cadence de tir'),
    ('侧别', 'Side', 'Сторона', 'Côté'),
    ('后坐', 'Recoil', 'Отдача', 'Recul'),
    ('板id', 'Plate ID', 'ID плиты', 'ID de plaque'),
    ('实例', 'Instance', 'Экземпляр', 'Instance'),
    ('来源', 'Source', 'Источник', 'Source'),
    ('内部模块', 'Internal modules', 'Внутренние модули', 'Modules internes'),
    ('碰撞体', 'Collision model', 'Коллизионная модель', 'Modèle de collision'),
    ('主炮塔', 'Main turret', 'Основная башня', 'Tourelle principale'),
    ('战斗炮塔', 'Battle turret', 'Боевая башня', 'Tourelle de combat'),
    ('战斗火炮', 'Battle gun', 'Боевое орудие', 'Canon de combat'),
    ('旧版编辑工具', 'Legacy editor tools', 'Старые инструменты редактирования', 'Outils d’édition hérités'),
    ('炮塔座圈', 'Turret ring', 'Погон башни', 'Couronne de tourelle'),
    ('炮塔装甲', 'Turret armor', 'Броня башни', 'Blindage de tourelle'),
    ('车体装甲', 'Hull armor', 'Броня корпуса', 'Blindage de caisse'),
    ('车体', 'Hull', 'Корпус', 'Caisse'),
    ('底盘', 'Chassis', 'Шасси', 'Châssis'),
    ('履带材质', 'Track material', 'Материал гусениц', 'Matériau de chenille'),
    ('履带', 'Tracks', 'Гусеницы', 'Chenilles'),
    ('负重轮', 'Road wheels', 'Опорные катки', 'Galets de roulement'),
    ('诱导轮', 'Idler wheel', 'Направляющее колесо', 'Roue tendeuse'),
    ('主动轮', 'Drive sprocket', 'Ведущее колесо', 'Pignon moteur'),
    ('托带轮', 'Return roller', 'Поддерживающий каток', 'Galet de retour'),
    ('悬挂', 'Suspension', 'Подвеска', 'Suspension'),
    ('装甲板', 'Armor plate', 'Бронеплита', 'Plaque de blindage'),
    ('装甲区', 'Armor zone', 'Зона брони', 'Zone de blindage'),
    ('装甲', 'Armor', 'Броня', 'Blindage'),
    ('碰撞', 'Collision', 'Столкновение', 'Collision'),
    ('物理底盘', 'Physical chassis', 'Физическое шасси', 'Châssis physique'),
    ('动态履带', 'Dynamic tracks', 'Динамические гусеницы', 'Chenilles dynamiques'),
    ('物理', 'Physics', 'Физика', 'Physique'),
    ('触发', 'Trigger', 'Триггер', 'Déclencheur'),
    ('乘员', 'Crew', 'Экипаж', 'Équipage'),
    ('车长', 'Commander', 'Командир', 'Chef de char'),
    ('炮手', 'Gunner', 'Наводчик', 'Tireur'),
    ('装填手', 'Loader', 'Заряжающий', 'Chargeur'),
    ('驾驶员', 'Driver', 'Механик-водитель', 'Conducteur'),
    ('弹药架', 'Ammo rack', 'Боеукладка', 'Râtelier de munitions'),
    ('弹药', 'Ammo', 'Боеприпасы', 'Munitions'),
    ('燃料', 'Fuel', 'Топливо', 'Carburant'),
    ('发动机', 'Engine', 'Двигатель', 'Moteur'),
    ('功率', 'Power', 'Мощность', 'Puissance'),
    ('耐久', 'Durability', 'Прочность', 'Durabilité'),
    ('模块伤害', 'Module damage', 'Урон модулям', 'Dégâts aux modules'),
    ('内部模块', 'Internal modules', 'Внутренние модули', 'Modules internes'),
    ('模块', 'Module', 'Модуль', 'Module'),
    ('部件', 'Part', 'Деталь', 'Pièce'),
    ('零件', 'Part', 'Деталь', 'Pièce'),
    ('组件', 'Component', 'Компонент', 'Composant'),
    ('挂点', 'Mount point', 'Точка крепления', 'Point de montage'),
    ('转轴', 'Pivot', 'Ось вращения', 'Pivot'),
    ('轴心', 'Pivot center', 'Центр вращения', 'Centre de pivot'),
    ('节点', 'Node', 'Узел', 'Nœud'),
    ('网格', 'Mesh', 'Сетка', 'Maillage'),
    ('顶点', 'Vertex', 'Вершина', 'Sommet'),
    ('三角面', 'Triangle', 'Треугольник', 'Triangle'),
    ('材质', 'Material', 'Материал', 'Matériau'),
    ('贴图', 'Texture', 'Текстура', 'Texture'),
    ('法线贴图', 'Normal map', 'Карта нормалей', 'Carte de normales'),
    ('法线', 'Normal', 'Нормаль', 'Normale'),
    ('粗糙度', 'Roughness', 'Шероховатость', 'Rugosité'),
    ('金属度', 'Metallic', 'Металличность', 'Métallicité'),
    ('着色', 'Shading', 'Затенение', 'Ombrage'),
    ('光照', 'Lighting', 'Освещение', 'Éclairage'),
    ('预览', 'Preview', 'Предпросмотр', 'Aperçu'),
    ('装配', 'Assembly', 'Сборка', 'Assemblage'),
    ('模型', 'Model', 'Модель', 'Modèle'),
    ('炮管', 'Gun barrel', 'Ствол орудия', 'Canon'),
    ('炮口', 'Muzzle', 'Дульный срез', 'Bouche du canon'),
    ('炮耳', 'Trunnion', 'Цапфа', 'Tourillon'),
    ('炮盾', 'Gun mantlet', 'Маска орудия', 'Mantelet du canon'),
    ('火炮', 'Gun', 'Орудие', 'Canon'),
    ('主炮', 'Main gun', 'Основное орудие', 'Canon principal'),
    ('副炮', 'Secondary gun', 'Вспомогательное орудие', 'Canon secondaire'),
    ('多炮管', 'Multi-barrel', 'Многоствольный', 'Multi-canon'),
    ('多炮塔', 'Multi-turret', 'Многобашенный', 'Multi-tourelle'),
    ('双管', 'Twin-barrel', 'Двуствольный', 'Double canon'),
    ('炮塔', 'Turret', 'Башня', 'Tourelle'),
    ('射界', 'Firing limits', 'Углы обстрела', 'Limites de tir'),
    ('俯仰角', 'Elevation angle', 'Угол возвышения', "Angle d'élévation"),
    ('俯仰', 'Elevation', 'Угол возвышения', 'Élévation'),
    ('装填时间', 'Reload time', 'Время перезарядки', 'Temps de rechargement'),
    ('装填', 'Reload', 'Перезарядка', 'Rechargement'),
    ('转向速度', 'Traverse speed', 'Скорость поворота', 'Vitesse de rotation'),
    ('控制方式', 'Control mode', 'Режим управления', 'Mode de contrôle'),
    ('齐射', 'Salvo', 'Залп', 'Salve'),
    ('瞄准', 'Aiming', 'Прицеливание', 'Visée'),
    ('精度', 'Accuracy', 'Точность', 'Précision'),
    ('穿深', 'Penetration', 'Пробитие', 'Pénétration'),
    ('伤害', 'Damage', 'Урон', 'Dégâts'),
    ('受击', 'Hit', 'Попадание', 'Impact'),
    ('弹种', 'Ammo type', 'Тип снаряда', 'Type de munition'),
    ('穿甲弹', 'AP shell', 'Бронебойный снаряд', 'Obus perforant'),
    ('高爆弹', 'HE shell', 'Осколочно-фугасный снаряд', 'Obus explosif'),
    ('炮控', 'Gun control', 'Управление орудием', 'Contrôle du canon'),
    ('火力', 'Firepower', 'Огневая мощь', 'Puissance de feu'),
    ('舱盖', 'Hatch', 'Люк', 'Écoutille'),
    ('油箱', 'Fuel tank', 'Топливный бак', 'Réservoir de carburant'),
    ('传动', 'Transmission', 'Трансмиссия', 'Transmission'),
    ('模组管理', 'Mod manager', 'Менеджер модов', 'Gestionnaire de mods'),
    ('前置模组', 'Prerequisite mods', 'Обязательные моды', 'Mods prérequis'),
    ('模组目录', 'Mod folder', 'Папка модов', 'Dossier des mods'),
    ('模组', 'Mod', 'Мод', 'Mod'),
    ('工坊', 'Workshop', 'Мастерская', 'Atelier'),
    ('工程文件', 'Project file', 'Файл проекта', 'Fichier de projet'),
    ('工程', 'Project', 'Проект', 'Projet'),
    ('客户端目录', 'Client folder', 'Папка клиента', 'Dossier du client'),
    ('客户端版本', 'Client version', 'Версия клиента', 'Version du client'),
    ('客户端', 'Client', 'Клиент', 'Client'),
    ('游戏', 'Game', 'Игра', 'Jeu'),
    ('车库', 'Garage', 'Ангар', 'Garage'),
    ('战斗', 'Battle', 'Бой', 'Bataille'),
    ('资源', 'Resource', 'Ресурс', 'Ressource'),
    ('候选', 'Candidate', 'Кандидат', 'Candidat'),
    ('实机', 'In-game', 'В игре', 'En jeu'),
    ('坦克工坊', 'Tank Workshop', 'Танковая мастерская', 'Atelier des chars'),
    ('飞机工坊', 'Aircraft Workshop', 'Авиационная мастерская', 'Atelier des aéronefs'),
    ('船舶工坊', 'Ship Workshop', 'Корабельная мастерская', 'Atelier des navires'),
    ('固定翼工坊', 'Fixed-Wing Workshop', 'Мастерская самолётов', 'Atelier des avions'),
    ('坦克', 'Tank', 'Танк', 'Char'),
    ('飞机', 'Aircraft', 'Самолёт', 'Avion'),
    ('直升机', 'Helicopter', 'Вертолёт', 'Hélicoptère'),
    ('固定翼', 'Fixed-wing', 'Самолёт', 'Avion'),
    ('船舶', 'Ship', 'Корабль', 'Navire'),
    ('船体', 'Hull', 'Корпус', 'Coque'),
    ('舰载武器', 'Naval weapons', 'Корабельное оружие', 'Armes navales'),
    ('浮力探针', 'Buoyancy probe', 'Зонд плавучести', 'Sonde de flottabilité'),
    ('浮力', 'Buoyancy', 'Плавучесть', 'Flottabilité'),
    ('航行', 'Sailing', 'Плавание', 'Navigation'),
    ('帆布', 'Sail cloth', 'Парусина', 'Tissu de voile'),
    ('帆', 'Sail', 'Парус', 'Voile'),
    ('起落架', 'Landing gear', 'Шасси', "Train d'atterrissage"),
    ('滚转', 'Roll', 'Крен', 'Roulis'),
    ('主旋翼', 'Main rotor', 'Несущий винт', 'Rotor principal'),
    ('尾桨', 'Tail rotor', 'Рулевой винт', 'Rotor de queue'),
    ('旋翼', 'Rotor', 'Винт', 'Rotor'),
    ('渲染', 'Render', 'Рендер', 'Rendu'),
    ('视口', 'Viewport', 'Вьюпорт', 'Viewport'),
    ('面板', 'Panel', 'Панель', 'Panneau'),
    ('场景', 'Scene', 'Сцена', 'Scène'),
    ('父子级', 'Parent-child hierarchy', 'Иерархия «родитель — потомок»', 'Hiérarchie parent-enfant'),
    ('声音', 'Sound', 'Звук', 'Son'),
    ('音量', 'Volume', 'Громкость', 'Volume'),
    ('音效', 'Sound effect', 'Звуковой эффект', 'Effet sonore'),
    ('炮声', 'Gun sound', 'Звук выстрела', 'Son du canon'),
    ('兼容性', 'Compatibility', 'Совместимость', 'Compatibilité'),
    ('冲突', 'Conflict', 'Конфликт', 'Conflit'),
    ('注册表', 'Registry', 'Реестр', 'Registre'),
    ('图标', 'Icon', 'Иконка', 'Icône'),
    ('隐藏车辆', 'Hidden vehicles', 'Скрытые машины', 'Véhicules cachés'),
    ('迷彩', 'Camouflage', 'Камуфляж', 'Camouflage'),
    ('涂装', 'Livery', 'Ливрея', 'Livrée'),
    ('水面', 'Water surface', 'Водная поверхность', "Surface de l'eau"),
    ('工作台', 'Workbench', 'Рабочая область', 'Espace de travail'),
    ('视图', 'View', 'Вид', 'Vue'),
    ('工具', 'Tools', 'Инструменты', 'Outils'),
    ('编辑', 'Edit', 'Правка', 'Édition'),
    ('文件', 'File', 'Файл', 'Fichier'),
    ('操作记录与验证', 'Operation Log & Validation', 'Журнал операций и проверка', 'Journal des opérations et validation'),
    ('场景与父子级', 'Scene & Hierarchy', 'Сцена и иерархия', 'Scène et hiérarchie'),
    ('对象与工程属性', 'Object & Project Properties', 'Свойства объекта и проекта', "Propriétés de l'objet et du projet"),
    ('组件 / 零件', 'Components / Parts', 'Компоненты / Детали', 'Composants / Pièces'),
    ('类型', 'Type', 'Тип', 'Type'),
    ('装配与挂点', 'Assembly & Mounts', 'Сборка и крепления', 'Assemblage et points de montage'),
    ('导出与验证', 'Export & Validation', 'Экспорт и проверка', 'Export et validation'),
    ('原版资源', 'Original Resources', 'Оригинальные ресурсы', "Ressources d'origine"),
    ('装甲与碰撞', 'Armor & Collision', 'Броня и столкновения', 'Blindage et collisions'),
    ('外部模型导入', 'External Model Import', 'Импорт внешней модели', 'Import de modèle externe'),
    ('游戏内组件组合', 'In-game Component Assembly', 'Сборка из игровых компонентов', 'Assemblage de composants du jeu'),
]

# Remove accidental placeholder/duplicate entries and keep deterministic order.
_glossary = {}
for _row in GLOSSARY_ROWS:
    if len(_row) != 4:
        continue
    _zh, _en, _ru, _fr = _row
    if _zh in _glossary:
        continue
    _glossary[_zh] = {'en': _en, 'ru': _ru, 'fr': _fr}
GLOSSARY = _glossary
TERM_RE = re.compile('|'.join(re.escape(term) for term in sorted(GLOSSARY, key=len, reverse=True)))
# For Russian/French labels, protect only terms where machine translation is
# known to pick the wrong domain word.  General UI words are left to the MT
# engine so its grammar and case agreement survive.
RU_FR_TERMS = {
    '前置模组', '前置检查', '内部模块', '碰撞体', '主炮塔', '炮塔座圈', '炮塔装甲',
    '车体装甲', '车体', '履带', '负重轮', '诱导轮', '主动轮', '托带轮', '悬挂',
    '装甲板', '装甲区', '装甲', '碰撞', '物理底盘', '动态履带', '乘员', '车长',
    '炮手', '装填手', '驾驶员', '弹药架', '弹药', '模块伤害', '转轴', '轴心',
    '炮管', '炮口', '炮耳', '炮盾', '火炮', '主炮', '副炮', '多炮管', '多炮塔',
    '双管', '炮塔', '射界', '俯仰角', '俯仰', '装填时间', '装填', '转向速度',
    '控制方式', '齐射', '穿甲弹', '高爆弹', '弹种', '炮控', '火力', '舱盖',
    '油箱', '隐藏车辆', '履带材质', '浮力探针', '主旋翼', '尾桨', '旋翼', '滚转',
    '起落架', '帆布', '舰载武器', '物理', '触发', '耐久', '炮声', '迷彩', '涂装',
    '水面', '火炮装填时间', '主炮装填时间', '炮塔射界', '炮塔站', '偏航组件',
    '炮耳组件', '外部模块', '间隙装甲', '滚阻', '极速', '俯角', '仰角', '长装填',
    '射速', '后坐', '板id', '战斗炮塔', '战斗火炮', '侧别',
}
RU_FR_TERM_RE = re.compile('|'.join(
    re.escape(term) for term in sorted(RU_FR_TERMS & set(GLOSSARY), key=len, reverse=True)))

# Chinese verbs: labels containing them are translated normally (not tokenised)
# for Russian/French so their grammar is kept intact.
VERBS = (
    '选择', '设置', '添加', '删除', '保存', '打开', '导出', '导入', '检查', '验证',
    '显示', '隐藏', '编辑', '创建', '生成', '加载', '读取', '写入', '应用', '取消',
    '完成', '关闭', '启动', '运行', '测试', '调整', '修改', '绑定', '移除', '复制',
    '粘贴', '搜索', '查找', '筛选', '预览', '确定', '返回', '进入', '切换', '更新',
    '刷新', '重置', '清除', '开始', '停止', '播放', '暂停', '移动', '旋转', '缩放',
    '确认', '继续', '跳过', '放弃', '恢复', '合并', '拆分', '安装', '卸载', '打包',
    '发布', '上传', '下载', '记录', '查看', '选中', '启用', '禁用', '保留', '覆盖',
    '报告', '提示', '要求', '等待', '处理', '失败', '成功', '支持', '允许', '禁止',
    '绑定', '解锁', '锁定', '校准', '重命名', '新建', '另存',
)


def has_cjk(text):
    return bool(CJK_RE.search(text or ''))


def docstring_ids(tree):
    result = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, 'body', None) or []
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                if isinstance(body[0].value.value, str):
                    result.add(id(body[0].value))
    return result


def percent_segments(value):
    if '%%' in value:
        # Handling escaped %% with placeholders is rare; skip and keep it literal.
        return None
    segments = []
    pos = 0
    count = 0
    for match in PERCENT_RE.finditer(value):
        if match.start() < pos:
            continue
        segments.append(value[pos:match.start()])
        pos = match.end()
        count += 1
    segments.append(value[pos:])
    return segments if count else None


def format_segments(value):
    try:
        parts = list(string.Formatter().parse(value))
    except ValueError:
        return None
    segments = []
    current = ''
    count = 0
    for literal, field, spec, conversion in parts:
        current += literal or ''
        if field is not None:
            segments.append(current)
            current = ''
            count += 1
    segments.append(current)
    return segments if count else None


def joined_segments(node):
    segments = []
    current = ''
    count = 0
    for part in node.values:
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            current += part.value
        else:
            segments.append(current)
            current = ''
            count += 1
    segments.append(current)
    return segments if count else None


def extract():
    strings = set()
    templates = {}
    files = sorted(path for path in PKG.rglob('*.py')
                   if '__pycache__' not in path.parts and path.name != 'i18n.py')
    for path in files:
        tree = ast.parse(path.read_text(encoding='utf-8'))
        skip = docstring_ids(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                segments = joined_segments(node)
                if segments and any(has_cjk(segment) for segment in segments):
                    templates.setdefault(tuple(segments), 'fstring')
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                value = node.value
                if not has_cjk(value):
                    continue
                strings.add(value)
                segments = percent_segments(value)
                if segments:
                    templates.setdefault(tuple(segments), 'percent')
                segments = format_segments(value)
                if segments:
                    templates.setdefault(tuple(segments), 'format')
    # Add template literal fragments to the string catalogue so exact/phrase
    # fallback and per-segment template fallback can always find them.
    for segments in templates:
        for segment in segments:
            if segment and has_cjk(segment):
                strings.add(segment)
    return files, strings, templates


def template_text(segments):
    parts = [segments[0]]
    for index, segment in enumerate(segments[1:]):
        parts.append('⟦P%d⟧' % index)
        parts.append(segment)
    return ''.join(parts)


def protect_terms(text, pattern=None):
    terms = []

    def replace(match):
        term = match.group(0)
        try:
            index = terms.index(term)
        except ValueError:
            index = len(terms)
            terms.append(term)
        return ' ⟦T%d⟧ ' % index

    return (pattern or TERM_RE).sub(replace, text), terms


def label_for_ru_fr(text):
    clean = re.sub(r'⟦[PT]\d+⟧', '', text or '').strip()
    if not clean:
        return False
    if any(ch in clean for ch in '，,。.；;！!？?\n的'):
        return False
    if any(verb in clean for verb in VERBS):
        return False
    return len(clean) <= 40


def cleaned_label(text):
    return re.sub(r'⟦[PT]\d+⟧', '', text or '').strip()


def protect_or_direct(text, lang, label_like=True):
    if lang == 'en':
        return protect_terms(text, TERM_RE)
    if lang in ('ru', 'fr'):
        # A standalone label that is itself a glossary entry uses the complete
        # terminology map (menus such as File/Edit/View, button captions, ...).
        if cleaned_label(text) in GLOSSARY:
            return protect_terms(text, TERM_RE)
        if label_like:
            return protect_terms(text, RU_FR_TERM_RE)
    return text, []


def restore_tokens(text, terms, lang):
    expected = set(range(len(terms)))
    found = {int(value) for value in T_TOKEN_RE.findall(text)}
    missing = found != expected

    def replace(match):
        index = int(match.group(1))
        if index >= len(terms):
            return match.group(0)
        return GLOSSARY[terms[index]][lang]

    text = T_TOKEN_RE.sub(replace, text)
    return text, missing


def restore_placeholders(text, count):
    found = [int(value) for value in P_TOKEN_RE.findall(text)]

    def replace(match):
        return '{' + match.group(1) + '}'

    text = P_TOKEN_RE.sub(replace, text)
    if sorted(found) != list(range(count)):
        return text, False
    return text, True


def clean_translation(text, lang, label_like=False, whitespace_from=None):
    if not isinstance(text, str):
        return text
    # The source (not the translated or token-protected text) owns the
    # intentional leading/trailing whitespace used for UI concatenation.
    reference = text if whitespace_from is None else whitespace_from
    lead = reference[:len(reference) - len(reference.lstrip())]
    trail = reference[len(reference.rstrip()):]
    core = text.strip()
    core = (core.replace('，', ', ').replace('。', '. ').replace('、', ', ')
                .replace('；', '; ').replace('：', ': ').replace('！', '! ')
                .replace('？', '? ').replace('（', ' (').replace('）', ') ')
                .replace('【', ' [').replace('】', '] '))
    core = re.sub(r'[ \t]+', ' ', core)
    core = re.sub(r'\s+([,.;:!?])', r'\1', core)
    core = core.strip()
    if label_like and core:
        core = core[0].upper() + core[1:]
    return lead + core + trail


def load_overrides():
    sys.path.insert(0, str(ROOT))
    from tank_workshop import i18n
    result = {key: {'en': value[0], 'ru': value[1], 'fr': value[2]}
              for key, value in i18n._TRANSLATIONS.items()}
    try:
        manual = json.loads(MANUAL_OVERRIDES.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        manual = {}
    for key, value in (manual.get('strings') or {}).items():
        if not isinstance(value, dict):
            continue
        entry = {lang: value[lang] for lang in LANGS if isinstance(value.get(lang), str)}
        if set(entry) == set(LANGS):
            result[key] = entry
    return result


def load_manual_templates():
    try:
        manual = json.loads(MANUAL_OVERRIDES.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    result = {}
    for item in (manual.get('templates') or []):
        if not isinstance(item, dict):
            continue
        segments = item.get('segments')
        translations = item.get('translations')
        if not isinstance(segments, list) or not isinstance(translations, dict):
            continue
        values = {lang: translations[lang] for lang in LANGS
                  if isinstance(translations.get(lang), str)}
        if set(values) == set(LANGS):
            result[tuple(segments)] = values
    return result


def translate_batch(session, texts, lang, batch_size=50):
    results = {}
    pending = list(dict.fromkeys(texts))
    while pending:
        batch = pending[:batch_size]
        pending = pending[batch_size:]
        payload = batch
        for attempt in range(5):
            try:
                response = session.post(
                    EDGE_URL, params={'from': 'zh-Hans', 'to': lang, 'isEnterpriseClient': 'false'},
                    headers={'User-Agent': UA, 'Content-Type': 'application/json'},
                    json=payload, timeout=120)
                if response.status_code == 200:
                    data = response.json()
                    if len(data) != len(payload):
                        raise ValueError('translation length mismatch')
                    for source, item in zip(payload, data):
                        results[source] = item['translations'][0]['text']
                    break
                if response.status_code in (408, 425, 429, 500, 502, 503, 504):
                    time.sleep(min(30, 1.5 ** attempt))
                    continue
                raise RuntimeError('translation HTTP %s: %s' % (response.status_code, response.text[:300]))
            except (requests.RequestException, ValueError, KeyError) as exc:
                if attempt == 4:
                    if len(payload) > 1:
                        half = len(payload) // 2
                        results.update(translate_batch(session, payload[:half], lang, half))
                        results.update(translate_batch(session, payload[half:], lang, len(payload) - half))
                        break
                    raise RuntimeError('translation failed for %r' % payload[0]) from exc
                time.sleep(min(30, 1.5 ** attempt))
        time.sleep(0.25)
    return results


def build(out_path=DEFAULT_OUT, report_path=DEFAULT_REPORT, extract_only=False, limit=None):
    files, strings, templates = extract()
    overrides = load_overrides()
    all_strings = sorted(set(strings) | set(overrides))
    template_items = sorted(templates)
    print('source files:', len(files), 'strings:', len(all_strings), 'templates:', len(template_items))
    if extract_only:
        print('override strings:', len(overrides))
        for item in sorted(template_items, key=lambda s: -sum(len(x) for x in s))[:20]:
            print('TEMPLATE', json.dumps(template_text(list(item)), ensure_ascii=False))
        return {
            'files': len(files), 'strings': len(all_strings),
            'templates': len(template_items), 'overrides': len(overrides),
        }
    strings_to_translate = [text for text in all_strings if text not in overrides]
    # Per-language prepared sources and per-item job information.
    item_jobs = []          # dicts with kind, source, lang, prepared, terms, label_like, segments
    jobs = {lang: set() for lang in LANGS}
    source_jobs = {}
    template_jobs = {}
    for text in strings_to_translate:
        for lang in LANGS:
            label_like = label_for_ru_fr(text) if lang in ('ru', 'fr') else True
            prepared, terms = protect_or_direct(text, lang, label_like)
            jobs[lang].add(prepared)
            job = {'kind': 'string', 'source': text, 'lang': lang,
                   'prepared': prepared, 'terms': terms, 'label_like': label_like}
            item_jobs.append(job)
            source_jobs[(text, lang)] = job
    for segments in template_items:
        source_template = template_text(list(segments))
        for lang in LANGS:
            label_like = label_for_ru_fr(source_template) if lang in ('ru', 'fr') else True
            prepared, terms = protect_or_direct(source_template, lang, label_like)
            jobs[lang].add(prepared)
            job = {'kind': 'template', 'segments': list(segments), 'lang': lang,
                   'prepared': prepared, 'terms': terms, 'label_like': label_like,
                   'count': len(segments) - 1}
            item_jobs.append(job)
            template_jobs[(tuple(segments), lang)] = job
    print('prepared jobs:', {lang: len(jobs[lang]) for lang in LANGS})
    session = requests.Session()
    session.headers.update({'User-Agent': UA})
    translations = {lang: {} for lang in LANGS}
    for lang in LANGS:
        print('translating', lang, '...', flush=True)
        translations[lang] = translate_batch(session, sorted(jobs[lang]), lang)
        print('translated', lang, len(translations[lang]), flush=True)
    # Check tokens; collect fallbacks for items whose protected tokens were lost.
    fallback = {lang: set() for lang in LANGS}
    for job in item_jobs:
        raw = translations[job['lang']].get(job['prepared'], '')
        tokens = set(T_TOKEN_RE.findall(raw)) | set(P_TOKEN_RE.findall(raw))
        expected = set()
        if job['kind'] == 'template':
            expected |= set(str(i) for i in range(job['count']))
            if '⟦T' in job['prepared']:
                expected |= set(T_TOKEN_RE.findall(job['prepared']))
        elif job['terms']:
            expected |= set(str(i) for i in range(len(job['terms'])))
        if job['kind'] == 'template':
            expected_p = set(str(i) for i in range(job['count']))
            if set(P_TOKEN_RE.findall(raw)) != expected_p:
                fallback[job['lang']].add(template_text(job['segments']))
            elif job['terms'] and set(T_TOKEN_RE.findall(raw)) != set(T_TOKEN_RE.findall(job['prepared'])):
                fallback[job['lang']].add(template_text(job['segments']))
        elif job['terms'] and set(T_TOKEN_RE.findall(raw)) != set(T_TOKEN_RE.findall(job['prepared'])):
            fallback[job['lang']].add(job['source'])
    for lang in LANGS:
        if fallback[lang]:
            print('fallback translating', lang, len(fallback[lang]), flush=True)
            translations[lang].update(translate_batch(session, sorted(fallback[lang]), lang))
    # Build exact translations.
    out_strings = {}
    missing = []
    leftover_cjk = []
    for text in all_strings:
        if text in overrides:
            out_strings[text] = dict(overrides[text])
            continue
        values = {}
        for lang in LANGS:
            # choose the original prepared/job variant for this exact string
            job = source_jobs.get((text, lang))
            raw = translations[lang].get(job['prepared'], '') if job else ''
            if job and raw:
                restored, bad = restore_tokens(raw, job['terms'], lang)
                if bad:
                    # Fallback: direct translation of the source.
                    raw = translations[lang].get(text, '')
                    restored = raw
            else:
                restored = translations[lang].get(text, '')
            restored = clean_translation(restored, lang, job['label_like'] if job else False,
                                         whitespace_from=text)
            if not restored:
                restored = text
                missing.append({'source': text, 'lang': lang})
            if has_cjk(restored):
                leftover_cjk.append({'source': text, 'lang': lang, 'target': restored})
            values[lang] = restored
        out_strings[text] = values
    # Build template translations.
    out_templates = []
    template_failures = []
    manual_templates = load_manual_templates()
    manual_template_count = 0
    for segments in template_items:
        source_template = template_text(list(segments))
        count = len(segments) - 1
        values = {}
        for lang in LANGS:
            job = template_jobs.get((tuple(segments), lang))
            raw = translations[lang].get(job['prepared'], '') if job else ''
            restored, bad = restore_tokens(raw, job['terms'], lang) if job else ('', True)
            if raw and not bad:
                target, ok = restore_placeholders(restored, count)
                if ok:
                    values[lang] = clean_translation(target, lang, job['label_like'],
                                                     whitespace_from=source_template)
        override = manual_templates.get(tuple(segments))
        if override:
            values.update(override)
            manual_template_count += 1
        if len(values) != len(LANGS):
            # Fallback: translate each segment individually and join with {i}.
            used_fallback = []
            for lang in LANGS:
                if lang in values:
                    continue
                used_fallback.append(lang)
                parts = []
                for index, segment in enumerate(segments):
                    if segment and has_cjk(segment):
                        segment_value = out_strings.get(segment, {}).get(lang) or segment
                    else:
                        segment_value = segment
                    parts.append(segment_value)
                    if index < count:
                        parts.append('{%d}' % index)
                values[lang] = ''.join(parts)
            template_failures.append({'template': source_template, 'fallback_languages': used_fallback})
        out_templates.append({
            'segments': list(segments),
            'translations': values,
        })
    catalog = {
        'schema': 1,
        'strings': out_strings,
        'templates': out_templates,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    report = {
        'status': 'BUILT',
        'files': [str(path.relative_to(ROOT)) for path in files],
        'string_count': len(all_strings),
        'template_count': len(template_items),
        'override_count': len(overrides),
        'manual_template_count': manual_template_count,
        'translated_string_count': len(out_strings),
        'missing': missing[:200],
        'missing_count': len(missing),
        'leftover_cjk_count': len(leftover_cjk),
        'leftover_cjk_sample': leftover_cjk[:200],
        'template_failures_count': len(template_failures),
        'template_failures_sample': template_failures[:50],
        'glossary_count': len(GLOSSARY),
        'languages': list(LANGS),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items()
                      if k not in ('files', 'missing', 'leftover_cjk_sample', 'template_failures_sample')},
                     ensure_ascii=False, indent=1))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extract-only', action='store_true')
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--report', type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    build(args.out, args.report, extract_only=args.extract_only)


if __name__ == '__main__':
    main()
