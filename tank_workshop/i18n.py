"""Runtime interface languages and the on-disk language preference.

The application keeps the Chinese source strings as translation keys.  Only the
startup shell (home page, workbench bar, window titles and the first-run
language dialog) is routed through this module for now; further dialogs can
call ``trs`` without changing the storage format.

The chosen language is written to a small per-user JSON file.  Tests and
diagnostics can redirect it with ``WOT_WORKSHOP_CONFIG_DIR``.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

# code, native name, English name
LANGUAGES = (
    ('zh_CN', '简体中文', 'Chinese (Simplified)'),
    ('en', 'English', 'English'),
    ('ru', 'Русский', 'Russian'),
    ('fr', 'Français', 'French'),
)
DEFAULT_LANGUAGE = 'zh_CN'
LANGUAGE_CODES = tuple(code for code, _, _ in LANGUAGES)

_current = DEFAULT_LANGUAGE

# Chinese source text -> (English, Russian, French)
_TRANSLATIONS = {
    # workbench shell / home page
    '坦克工坊': ('Tank Workshop', 'Танковая мастерская', 'Atelier des chars'),
    '飞机工坊': ('Aircraft Workshop', 'Авиационная мастерская', 'Atelier des aéronefs'),
    '船舶工坊': ('Ship Workshop', 'Корабельная мастерская', 'Atelier des navires'),
    '固定翼工坊': ('Fixed-Wing Workshop', 'Мастерская самолётов', 'Atelier des avions'),
    '模型编辑': ('Model', 'Модель', 'Modèle'),
    '炮塔与火炮': ('Turret & Gun', 'Башня и орудие', 'Tourelle et canon'),
    '机动数据': ('Mobility', 'Подвижность', 'Mobilité'),
    '装甲与碰撞': ('Armor & Collision', 'Броня и столкновения', 'Blindage et collisions'),
    '内部模块': ('Internal Modules', 'Внутренние модули', 'Modules internes'),
    '车辆数据': ('Vehicle Data', 'Данные машины', 'Données du véhicule'),
    '检查与导出': ('Review & Export', 'Проверка и экспорт', 'Vérification et export'),
    '机体模型': ('Airframe Model', 'Модель планера', 'Modèle de cellule'),
    '起落架收放': ('Landing Gear', 'Шасси', 'Train d’atterrissage'),
    '滚转原点与预览': ('Roll Pivot & Preview', 'Ось крена и предпросмотр', 'Pivot de roulis et aperçu'),
    '船体与挂点': ('Hull & Mounts', 'Корпус и крепления', 'Coque et points de montage'),
    '航行与浮力': ('Sailing & Buoyancy', 'Ход и плавучесть', 'Navigation et flottabilité'),
    '舰载武器': ('Ship Weapons', 'Корабельное оружие', 'Armes du navire'),
    '乘员与模块': ('Crew & Modules', 'Экипаж и модули', 'Équipage et modules'),
    '机体与挂点': ('Airframe & Mounts', 'Планер и крепления', 'Cellule et points de montage'),
    '主旋翼与尾桨': ('Main Rotor & Tail Rotor', 'Несущий и рулевой винты', 'Rotor principal et rotor de queue'),
    '飞行控制': ('Flight Control', 'Управление полётом', 'Commande de vol'),
    '下洗流': ('Downwash', 'Спутный поток', 'Souffle du rotor'),
    '机载武器': ('Airborne Weapons', 'Авиационное вооружение', 'Armement embarqué'),
    '先选择游戏内组件组合或外部模型导入，再使用同一套火炮、机动、装甲和车辆设置。': (
        'Choose in-game component assembly or external model import, then use the same gun, mobility, armor and vehicle settings.',
        'Выберите сборку из игровых компонентов или импорт внешней модели, затем используйте те же настройки орудия, подвижности, брони и машины.',
        'Choisissez l’assemblage de composants du jeu ou l’import d’un modèle externe, puis utilisez les mêmes réglages d’arme, de mobilité, de blindage et de véhicule.'),
    '选择直升机或固定翼，导入外部模型并进入对应机型工坊。': (
        'Choose a helicopter or fixed-wing aircraft, import an external model and enter the matching workshop.',
        'Выберите вертолёт или самолёт, импортируйте внешнюю модель и перейдите в соответствующую мастерскую.',
        'Choisissez un hélicoptère ou un avion, importez un modèle externe et entrez dans l’atelier correspondant.'),
    '导入船体，配置挂点、航行与浮力，复用武器、装甲和内部模块编辑流程。': (
        'Import a hull, configure mounts, sailing and buoyancy, and reuse the weapon, armor and internal-module editors.',
        'Импортируйте корпус, настройте крепления, ход и плавучесть и используйте редакторы вооружения, брони и внутренних модулей.',
        'Importez une coque, configurez les points de montage, la navigation et la flottabilité, et réutilisez les éditeurs d’armes, de blindage et de modules internes.'),
    '游戏内组件组合': ('In-game Component Assembly', 'Сборка из игровых компонентов', 'Assemblage de composants du jeu'),
    '开始组合模型': ('Start assembling', 'Начать сборку', 'Commencer l’assemblage'),
    '从客户端选择底盘、车体、炮塔和火炮，完成模型装配。': (
        'Select chassis, hull, turret and gun from the client to assemble the model.',
        'Выберите шасси, корпус, башню и орудие в клиенте, чтобы собрать модель.',
        'Sélectionnez châssis, caisse, tourelle et canon dans le client pour assembler le modèle.'),
    '选择组件': ('Select Components', 'Выбор компонентов', 'Sélection des composants'),
    '装配模型': ('Assemble Model', 'Сборка модели', 'Assemblage du modèle'),
    '进入共同编辑流程': ('Enter Shared Editing', 'Перейти к общему редактору', 'Passer à l’édition commune'),
    '外部模型导入': ('External Model Import', 'Импорт внешней модели', 'Import de modèle externe'),
    '开始导入模型': ('Start importing', 'Начать импорт', 'Commencer l’import'),
    '导入 OBJ 或 ZIP 模型，完成部件绑定与轴心编辑。': (
        'Import an OBJ or ZIP model, then bind parts and edit pivots.',
        'Импортируйте модель OBJ или ZIP, затем привяжите детали и задайте оси.',
        'Importez un modèle OBJ ou ZIP, puis liez les pièces et modifiez les pivots.'),
    '导入模型': ('Import Model', 'Импорт модели', 'Import du modèle'),
    '编辑部件': ('Edit Parts', 'Редактирование деталей', 'Édition des pièces'),
    '进入工作台': ('Enter Workshop', 'Войти в мастерскую', 'Entrer dans l’atelier'),
    'WoT 载具工坊': ('WoT Vehicle Workshop', 'Мастерская техники WoT', 'Atelier de véhicules WoT'),
    '选择载具类型；模型来源在工坊内选择。': (
        'Choose a vehicle type; select the model source inside its workshop.',
        'Выберите тип техники; источник модели выбирается внутри мастерской.',
        'Choisissez un type de véhicule ; la source du modèle se choisit dans l’atelier.'),
    '打开已有工程': ('Open Existing Project', 'Открыть существующий проект', 'Ouvrir un projet existant'),
    '工程文件仍使用 .wotproj；已有工程可从文件菜单或编辑器入口继续。': (
        'Projects still use .wotproj; existing projects can be resumed from the File menu or editor entry.',
        'Проекты по-прежнему используют .wotproj; существующие проекты открываются из меню «Файл» или из редактора.',
        'Les projets utilisent toujours .wotproj ; un projet existant peut être repris depuis le menu Fichier ou l’entrée de l’éditeur.'),
    '语言': ('Language', 'Язык', 'Langue'),
    '返回工坊首页': ('Back to Workshop Home', 'На главную мастерской', 'Retour à l’accueil de l’atelier'),
    '继续当前坦克工程': ('Continue Current Tank Project', 'Продолжить текущий проект танка', 'Continuer le projet de char en cours'),
    '坦克工坊 · 选择模型来源': ('Tank Workshop · Select Model Source', 'Танковая мастерская · Источник модели', 'Atelier des chars · Source du modèle'),
    '只在模型获取方式上分开；模型完成后，两种来源共用全部编辑步骤。': (
        'Only model acquisition differs; after the model is ready, both sources share all editing steps.',
        'Различается только способ получения модели; после её готовности оба источника используют все этапы редактирования.',
        'Seule l’acquisition du modèle diffère ; une fois le modèle prêt, les deux sources partagent toutes les étapes d’édition.'),
    '扩展载具类型': ('Extended Vehicle Types', 'Расширенные типы техники', 'Types de véhicules étendus'),
    '多炮塔坦克（预留）': ('Multi-turret Tank (Reserved)', 'Многобашенный танк (резерв)', 'Char multi-tourelles (réservé)'),
    '预留多炮塔独立控制与武器配置入口，后续接入。': (
        'Reserved entry for independent multi-turret control and weapon configuration; to be connected later.',
        'Резерв для независимого управления несколькими башнями и настройки вооружения; будет подключено позже.',
        'Entrée réservée pour le contrôle indépendant des tourelles multiples et la configuration des armes ; à connecter ultérieurement.'),
    '共同流程：': ('Shared workflow: ', 'Общий процесс: ', 'Processus commun : '),
    '飞机工坊 · 选择机型': ('Aircraft Workshop · Select Type', 'Авиационная мастерская · Выбор типа', 'Atelier des aéronefs · Choix du type'),
    '直升机使用旋翼与飞行控制流程；固定翼当前开放外部模型导入与模型工程保存。': (
        'Helicopters use the rotor and flight-control workflow; fixed-wing currently offers external model import and model project saving.',
        'Вертолёты используют процесс несущих винтов и управления полётом; для самолётов доступны импорт внешней модели и сохранение проекта.',
        'Les hélicoptères utilisent le flux rotors et commande de vol ; les avions proposent actuellement l’import de modèle externe et l’enregistrement du projet.'),
    '直升机': ('Helicopter', 'Вертолёт', 'Hélicoptère'),
    '进入直升机工坊': ('Enter Helicopter Workshop', 'Войти в мастерскую вертолётов', 'Entrer dans l’atelier des hélicoptères'),
    '导入机体，绑定主旋翼与尾桨，配置飞行、武器和下洗流。': (
        'Import an airframe, bind the main and tail rotors, and configure flight, weapons and downwash.',
        'Импортируйте планер, привяжите несущий и рулевой винты, настройте полёт, вооружение и спутный поток.',
        'Importez une cellule, liez les rotors principal et de queue, et configurez le vol, l’armement et le souffle.'),
    '固定翼飞机': ('Fixed-Wing Aircraft', 'Самолёт', 'Avion à voilure fixe'),
    '导入固定翼模型': ('Import Fixed-Wing Model', 'Импорт модели самолёта', 'Importer un modèle d’avion'),
    '导入 OBJ / ZIP 机体模型，保留零件与材质，保存固定翼模型工程。': (
        'Import an OBJ / ZIP airframe model, keep parts and materials, and save a fixed-wing model project.',
        'Импортируйте модель планера OBJ / ZIP, сохраните детали и материалы и сохраните проект самолёта.',
        'Importez un modèle de cellule OBJ / ZIP, conservez pièces et matériaux et enregistrez un projet d’avion.'),
    '工程编辑': ('Project Editing', 'Редактирование проекта', 'Édition du projet'),
    '制作工作台': ('Authoring Workbench', 'Рабочая мастерская', 'Atelier de création'),
    '工作台首页': ('Workshop Home', 'Главная мастерской', 'Accueil de l’atelier'),
    '下一步': ('Next', 'Далее', 'Suivant'),
    '完成': ('Finish', 'Готово', 'Terminer'),
    '撤销': ('Undo', 'Отменить', 'Annuler'),
    '撤销上一步（Ctrl+Z）': ('Undo last action (Ctrl+Z)', 'Отменить последнее действие (Ctrl+Z)', 'Annuler la dernière action (Ctrl+Z)'),
    '重做': ('Redo', 'Повторить', 'Rétablir'),
    '重做（Ctrl+Y / Ctrl+Shift+Z）': ('Redo (Ctrl+Y / Ctrl+Shift+Z)', 'Повторить (Ctrl+Y / Ctrl+Shift+Z)', 'Rétablir (Ctrl+Y / Ctrl+Shift+Z)'),
    '保存': ('Save', 'Сохранить', 'Enregistrer'),
    '检查 / 导出': ('Review / Export', 'Проверка / экспорт', 'Vérifier / Exporter'),
    # application shell / window titles / home-flow prompts
    'WoT 坦克工坊 · 开发版': ('WoT Tank Workshop · Development', 'Танковая мастерская WoT · Разработка', 'Atelier des chars WoT · Développement'),
    'WoT 坦克工坊': ('WoT Tank Workshop', 'Танковая мастерская WoT', 'Atelier des chars WoT'),
    'WoT 飞机工坊': ('WoT Aircraft Workshop', 'Авиационная мастерская WoT', 'Atelier des aéronefs WoT'),
    'WoT 船舶工坊': ('WoT Ship Workshop', 'Корабельная мастерская WoT', 'Atelier des navires WoT'),
    'WoT 固定翼工坊': ('WoT Fixed-Wing Workshop', 'Мастерская самолётов WoT', 'Atelier des avions WoT'),
    'WoT 坦克工坊 · 选择模型来源': ('WoT Tank Workshop · Select Model Source', 'Танковая мастерская WoT · Источник модели', 'Atelier des chars WoT · Source du modèle'),
    '未命名工程': ('Untitled project', 'Проект без имени', 'Projet sans nom'),
    'WoT 飞机工坊 · 选择机型': ('WoT Aircraft Workshop · Select Type', 'Авиационная мастерская WoT · Выбор типа', 'Atelier des aéronefs WoT · Choix du type'),
    '打开已有工坊工程': ('Open Existing Workshop Project', 'Открыть существующий проект мастерской', 'Ouvrir un projet d’atelier existant'),
    '工坊工程': ('Workshop projects', 'Проекты мастерской', 'Projets d’atelier'),
    '打开工程': ('Open Project', 'Открыть проект', 'Ouvrir le projet'),
    '放弃当前未保存修改，打开所选工程？': (
        'Discard unsaved changes and open the selected project?',
        'Отменить несохранённые изменения и открыть выбранный проект?',
        'Abandonner les modifications non enregistrées et ouvrir le projet sélectionné ?'),
    '新建船舶工程': ('New Ship Project', 'Новый проект корабля', 'Nouveau projet de navire'),
    '放弃当前未保存修改，创建船舶工程？': (
        'Discard unsaved changes and create a ship project?',
        'Отменить несохранённые изменения и создать проект корабля?',
        'Abandonner les modifications non enregistrées et créer un projet de navire ?'),
    '新建固定翼工程': ('New Fixed-Wing Project', 'Новый проект самолёта', 'Nouveau projet d’avion'),
    '放弃当前未保存修改，创建固定翼模型工程？': (
        'Discard unsaved changes and create a fixed-wing model project?',
        'Отменить несохранённые изменения и создать проект модели самолёта?',
        'Abandonner les modifications non enregistrées et créer un projet de modèle d’avion ?'),
    '新建飞机工程': ('New Aircraft Project', 'Новый проект авиации', 'Nouveau projet d’aéronef'),
    '放弃当前未保存修改，创建新飞机工程？': (
        'Discard unsaved changes and create a new aircraft project?',
        'Отменить несохранённые изменения и создать новый проект авиации?',
        'Abandonner les modifications non enregistrées et créer un nouveau projet d’aéronef ?'),
    '新建坦克工程': ('New Tank Project', 'Новый проект танка', 'Nouveau projet de char'),
    '放弃当前未保存修改，创建新坦克工程？': (
        'Discard unsaved changes and create a new tank project?',
        'Отменить несохранённые изменения и создать новый проект танка?',
        'Abandonner les modifications non enregistrées et créer un nouveau projet de char ?'),
    '游戏导出（待接入）': ('Game export (not connected)', 'Экспорт в игру (не подключён)', 'Export vers le jeu (non connecté)'),
    '退出': ('Exit', 'Выход', 'Quitter'),
    '工程有未保存修改，保存后退出？': (
        'The project has unsaved changes. Save and exit?',
        'В проекте есть несохранённые изменения. Сохранить и выйти?',
        'Le projet contient des modifications non enregistrées. Enregistrer et quitter ?'),
    '语言已保存': ('Language saved', 'Язык сохранён', 'Langue enregistrée'),
    '界面语言将在下次启动时生效。': (
        'The interface language will take effect on the next launch.',
        'Язык интерфейса вступит в силу при следующем запуске.',
        'La langue de l’interface prendra effet au prochain lancement.'),
    # language dialog
    '选择界面语言': ('Choose Interface Language', 'Выберите язык интерфейса', 'Choisissez la langue de l’interface'),
    '请选择界面语言。之后可在工坊首页更改。': (
        'Choose the interface language. You can change it later from the Workshop home page.',
        'Выберите язык интерфейса. Позже его можно изменить на главной странице мастерской.',
        'Choisissez la langue de l’interface. Vous pourrez la modifier plus tard depuis la page d’accueil de l’atelier.'),
    '开始使用': ('Continue', 'Продолжить', 'Continuer'),
    '取消': ('Cancel', 'Отмена', 'Annuler'),
    # prerequisite status (home status bar)
    '前置模组：已就绪': ('Prerequisites: ready', 'Предварительные моды: готово', 'Prérequis : prêts'),
    '前置模组：已自动安装': ('Prerequisites: installed automatically', 'Предварительные моды: установлены автоматически', 'Prérequis : installés automatiquement'),
    '前置模组：未找到客户端': ('Prerequisites: client not found', 'Предварительные моды: клиент не найден', 'Prérequis : client introuvable'),
    '前置模组：未选择客户端': ('Prerequisites: no client selected', 'Предварительные моды: клиент не выбран', 'Prérequis : aucun client sélectionné'),
    '前置模组：客户端路径无效': ('Prerequisites: invalid client path', 'Предварительные моды: неверный путь к клиенту', 'Prérequis : chemin du client invalide'),
    '选择 WoT 客户端目录': ('Choose the WoT client folder', 'Выберите папку клиента WoT', 'Choisir le dossier du client WoT'),
    '请先在“车辆”页选择 WoT 客户端目录。': (
        'Choose your WoT client folder in the Vehicle tab first.',
        'Сначала выберите папку клиента WoT на вкладке «Машина».',
        'Choisissez d’abord le dossier du client WoT dans l’onglet Véhicule.'),
    '所选目录不是有效的 WoT 客户端（缺少 res/packages/scripts.pkg）。': (
        'The selected folder is not a valid WoT client (res/packages/scripts.pkg is missing).',
        'Выбранная папка не является клиентом WoT (отсутствует res/packages/scripts.pkg).',
        'Le dossier sélectionné n’est pas un client WoT valide (res/packages/scripts.pkg manquant).'),
    '前置模组：检查失败': ('Prerequisites: check failed', 'Предварительные моды: ошибка проверки', 'Prérequis : échec de la vérification'),
    '语言设置写入失败，本次会话仍使用所选语言。': (
        'Could not save the language setting; this session still uses the selected language.',
        'Не удалось сохранить язык; в этом сеансе используется выбранный язык.',
        'Impossible d’enregistrer la langue ; cette session utilise la langue choisie.'),
    '<客户端根>/mods/': (
        '<client root>/mods/', '<корень клиента>/mods/', '<racine du client>/mods/'),
    '<版本目录>': (
        '<version folder>', '<папка версии>', '<dossier de version>'),
}


def language_codes():
    return LANGUAGE_CODES


def native_name(code):
    for candidate, native, _english in LANGUAGES:
        if candidate == code:
            return native
    return code


def english_name(code):
    for candidate, _native, english in LANGUAGES:
        if candidate == code:
            return english
    return code


def get_language():
    return _current


def set_language(code):
    """Set the in-process language, used by the app and by tests."""
    global _current
    if code not in LANGUAGE_CODES:
        raise ValueError('unsupported language: %r' % (code,))
    _current = code
    return _current


# The generated catalogue covers every Chinese literal in the package.  The
# hand-written `_TRANSLATIONS` above always takes precedence.
_CATALOG = None
_TEMPLATES = None
_PHRASE_TRIE = None
_TRANSLATION_CACHE = {}
_CJK_RE = re.compile(r'[\u4e00-\u9fff]')
_PLACEHOLDER_BRACE_RE = re.compile(r'\{(\d+)\}')


def _catalog_path():
    path = Path(__file__).resolve().with_name('translations.json')
    if path.is_file():
        return path
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        candidate = Path(meipass) / 'tank_workshop' / 'translations.json'
        if candidate.is_file():
            return candidate
    return path


def _load_catalog():
    global _CATALOG, _TEMPLATES, _PHRASE_TRIE
    if _CATALOG is not None:
        return
    try:
        data = json.loads(_catalog_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = {}
    strings = data.get('strings') if isinstance(data, dict) else None
    _CATALOG = strings if isinstance(strings, dict) else {}
    templates = []
    for item in (data.get('templates') if isinstance(data, dict) else None) or []:
        segments = item.get('segments') if isinstance(item, dict) else None
        translations = item.get('translations') if isinstance(item, dict) else None
        if not isinstance(segments, list) or len(segments) < 2 or not isinstance(translations, dict):
            continue
        count = len(segments) - 1
        pieces = []
        for index, segment in enumerate(segments):
            pieces.append(re.escape(str(segment)))
            if index < count:
                pieces.append('(.*?)')
        try:
            pattern = re.compile(r'\A' + ''.join(pieces) + r'\Z', re.DOTALL)
        except re.error:
            continue
        templates.append((sum(len(str(segment)) for segment in segments), pattern, translations))
    templates.sort(key=lambda row: row[0], reverse=True)
    _TEMPLATES = templates
    _PHRASE_TRIE = None


def _lookup_string(code, text):
    values = _TRANSLATIONS.get(text)
    if values is not None:
        if isinstance(values, dict):
            return values.get(code)
        try:
            return values[LANGUAGE_CODES.index(code) - 1]
        except (IndexError, TypeError, ValueError):
            return None
    _load_catalog()
    entry = _CATALOG.get(text)
    if isinstance(entry, dict):
        return entry.get(code)
    if isinstance(entry, (list, tuple)) and len(entry) >= 3:
        try:
            return entry[LANGUAGE_CODES.index(code) - 1]
        except (IndexError, TypeError, ValueError):
            return None
    return None


def _phrase_trie():
    global _PHRASE_TRIE
    _load_catalog()
    if _PHRASE_TRIE is None:
        root = {}
        for source in _CATALOG:
            if not isinstance(source, str) or len(source) < 2 or not _CJK_RE.search(source):
                continue
            node = root
            for character in source:
                node = node.setdefault(character, {})
            node[None] = source
        _PHRASE_TRIE = root
    return _PHRASE_TRIE


def _normalize_punctuation(text):
    return (text.replace('，', ', ').replace('。', '. ').replace('、', ', ')
                .replace('；', '; ').replace('：', ': ').replace('！', '! ')
                .replace('？', '? ').replace('（', ' (').replace('）', ') '))


def _looks_like_path(text):
    if '\\' in text or '://' in text or re.search(r'\b[A-Za-z]:[\\/]', text):
        return True
    # A slash-separated token ending in a file extension is a path, while
    # labels such as "X/Y/Z" or "Turret / Part" are not.
    if '/' in text and ' ' not in text and '.' in text.rsplit('/', 1)[-1]:
        return True
    return False


def _translate_by_phrases(text, code):
    if not _CJK_RE.search(text) or _looks_like_path(text):
        return None
    trie = _phrase_trie()
    parts = []
    matched = False
    uncovered = False
    index = 0
    length = len(text)
    while index < length:
        node = trie
        loop = index
        best = None
        while loop < length and text[loop] in node:
            node = node[text[loop]]
            loop += 1
            if None in node:
                best = (loop, node[None])
        if best:
            end, source = best
            target = _lookup_string(code, source)
            if target is None:
                parts.append(text[index:end])
                uncovered = uncovered or bool(_CJK_RE.search(text[index:end]))
            else:
                parts.append(target)
                matched = True
            index = end
            continue
        character = text[index]
        parts.append(character)
        if _CJK_RE.match(character):
            uncovered = True
        index += 1
    if not matched or uncovered:
        return None
    return _normalize_punctuation(''.join(parts))


def _fill_template(template, groups):
    def replace(match):
        index = int(match.group(1))
        if index < len(groups):
            return groups[index]
        return match.group(0)
    return _PLACEHOLDER_BRACE_RE.sub(replace, template)


def text_for(code, text):
    """Translate a Chinese source string for an explicit language code."""
    if code == 'zh_CN' or code not in LANGUAGE_CODES or not isinstance(text, str):
        return text
    translated = _lookup_string(code, text)
    return translated if isinstance(translated, str) else text


def translate_text(text, code=None, *, phrases=True):
    """Translate any UI string, covering exact keys, templates and composites."""
    if not isinstance(text, str) or not text or not _CJK_RE.search(text):
        return text
    code = _current if code is None else code
    if code == 'zh_CN' or code not in LANGUAGE_CODES:
        return text
    key = (code, text)
    if key in _TRANSLATION_CACHE:
        return _TRANSLATION_CACHE[key]
    translated = _lookup_string(code, text)
    if translated is None:
        _load_catalog()
        for _literal_length, pattern, templates in _TEMPLATES or []:
            match = pattern.match(text)
            if not match:
                continue
            target = templates.get(code)
            if isinstance(target, str) and target:
                translated = _fill_template(target, list(match.groups()))
                break
    if translated is None and phrases:
        translated = _translate_by_phrases(text, code)
    if translated is None:
        translated = text
    _TRANSLATION_CACHE[key] = translated
    return translated


def trs(text):
    """Translate a Chinese source string for the active language."""
    return translate_text(text, _current)


_active_preferences_path = None


def config_candidates():
    """Writable settings locations, most preferred first.

    ``WOT_WORKSHOP_CONFIG_DIR`` is an explicit override used by tests and
    diagnostics and is honoured exclusively.  Otherwise the per-user config
    directory is tried first, followed by fallbacks so a read-only profile or
    a sandboxed launch cannot stop the application from starting.
    """
    override = os.environ.get('WOT_WORKSHOP_CONFIG_DIR')
    if override:
        return [Path(override) / 'settings.json']
    paths = []
    if os.name == 'nt':
        for variable in ('LOCALAPPDATA', 'APPDATA'):
            base = os.environ.get(variable)
            if base:
                paths.append(Path(base) / 'WoTWorkshop' / 'settings.json')
        paths.append(Path.home() / '.wotworkshop' / 'settings.json')
        if getattr(sys, 'frozen', False):
            paths.append(Path(sys.executable).resolve().parent / 'WoTWorkshop_settings' / 'settings.json')
        else:
            paths.append(Path(__file__).resolve().parent.parent / 'WoTWorkshop_settings' / 'settings.json')
    else:
        paths.append(Path(os.environ.get('XDG_CONFIG_HOME') or (Path.home() / '.config')) / 'WoTWorkshop' / 'settings.json')
        paths.append(Path.home() / '.wotworkshop' / 'settings.json')
    paths.append(Path(tempfile.gettempdir()) / 'WoTWorkshop' / 'settings.json')
    unique = []
    seen = set()
    for path in paths:
        key = str(path).casefold()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def config_dir():
    override = os.environ.get('WOT_WORKSHOP_CONFIG_DIR')
    if override:
        return Path(override)
    return config_candidates()[0].parent


def preferences_path():
    return _active_preferences_path or config_candidates()[0]


def load_preferences():
    global _active_preferences_path
    candidates = config_candidates()
    if _active_preferences_path not in candidates:
        _active_preferences_path = None
    for path in candidates:
        try:
            value = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(value, dict):
            _active_preferences_path = path
            return value
    return {}


def save_preferences(values):
    global _active_preferences_path
    text = json.dumps(values, ensure_ascii=False, indent=2) + '\n'
    candidates = config_candidates()
    if _active_preferences_path in candidates:
        candidates = [_active_preferences_path] + [path for path in candidates if path != _active_preferences_path]
    last_error = None
    for path in candidates:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
            _active_preferences_path = path
            return path
        except OSError as exc:
            last_error = exc
    raise last_error or OSError('no writable settings location')


def saved_language():
    value = load_preferences().get('language')
    return value if value in LANGUAGE_CODES else None


def is_first_run():
    return saved_language() is None


def save_language(code):
    if code not in LANGUAGE_CODES:
        raise ValueError('unsupported language: %r' % (code,))
    values = load_preferences()
    values['language'] = code
    return save_preferences(values)


def initialize_language(parent=None):
    """Apply the saved language, or ask once on the very first launch.

    The dialog is shown only from the normal application entry point.  Direct
    Window construction in tests and diagnostics keeps the deterministic
    Chinese default and never touches the user's preference file.
    """
    code = saved_language()
    if code:
        set_language(code)
        return code
    from PySide6.QtWidgets import QApplication
    from .language_dialog import choose_language
    app = QApplication.instance()
    previous = app.quitOnLastWindowClosed() if app is not None else None
    if app is not None:
        # The dialog closes before the main window exists.  With the default
        # quitOnLastWindowClosed=True Qt sees the last window close and quits
        # the application, so the main window never stays open.
        app.setQuitOnLastWindowClosed(False)
    try:
        code = choose_language(parent, current=DEFAULT_LANGUAGE, first_run=True)
    finally:
        if app is not None:
            app.setQuitOnLastWindowClosed(previous)
    if code:
        set_language(code)
        try:
            save_language(code)
        except OSError:
            # The interface language still applies to this session; the next
            # launch simply asks again if no writable settings path exists.
            pass
        return code
    set_language(DEFAULT_LANGUAGE)
    return DEFAULT_LANGUAGE
