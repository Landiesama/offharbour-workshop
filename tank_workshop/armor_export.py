"""Keep project-only collision edits from disappearing during vehicle export."""

def armor_change_count(scene):
    overrides=scene.settings.get('armor_design',{}).get('overrides',{})
    return sum(len(faces) for faces in overrides.values() if isinstance(faces,dict))


def ensure_armor_exportable(scene):
    changes=armor_change_count(scene)
    imported=any(surface.get('provenance')=='collision_obj' for surface in scene.settings.get('armor_surfaces',[]))
    native_enabled=scene.settings.get('armor_native_enabled') is True
    native_only=bool(scene.settings.get('armor_surfaces')) and all(s.get('provenance')=='havok' for s in scene.settings['armor_surfaces'])
    if imported and scene.settings.get('collision_geometry_recipe'):
        # The complete writer verifies the recipe's exact component-local
        # geometry digest and all three branches before committing any files.
        return
    if native_enabled and native_only and not imported:
        # The native exporter subsequently verifies complete region edits, source
        # instances and both collision paths; it must fail rather than fall back.
        from .armor_editor import normalize_surfaces
        normalize_surfaces(scene.settings['armor_surfaces'])
        return
    if changes or imported:
        raise ValueError('碰撞 OBJ 或未绑定原生碰撞的装甲修改仅保存在工程中（逐面修改 %d 项）；需绑定原生碰撞部件或完整三分支物理输入后再导出。'%changes)
