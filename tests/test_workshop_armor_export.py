"""Edits without a native collision binding stay in the project; native edits export."""
import unittest
from types import SimpleNamespace
from tank_workshop.armor_export import ensure_armor_exportable,armor_change_count

class ArmorExportTests(unittest.TestCase):
    def test_unchanged_native_collision_preview_can_export(self):
        scene=SimpleNamespace(settings={'armor_surfaces':[{'provenance':'havok'}],'armor_design':{'overrides':{'body':{}}}})
        self.assertEqual(armor_change_count(scene),0);ensure_armor_exportable(scene)
    def test_native_bound_edits_pass_the_guard(self):
        scene=SimpleNamespace(settings={'armor_surfaces':[{'provenance':'havok','id':'body','positions':[[0,0,0],[1,0,0],[0,1,0]],'indices':[[0,1,2]],'thickness':[300],'armor_types':['spaced'],'material_ids':[0]}],
                                        'armor_native_enabled':True,
                                        'armor_design':{'overrides':{'body':{'0':{'thickness':300,'armor_type':'spaced'}}}}})
        self.assertEqual(armor_change_count(scene),1);ensure_armor_exportable(scene)
    def test_unbound_face_edit_blocks_with_actionable_message(self):
        scene=SimpleNamespace(settings={'armor_design':{'overrides':{'body':{'0':{'thickness':300,'armor_type':'spaced'}}}}})
        with self.assertRaisesRegex(ValueError,'原生碰撞部件'):ensure_armor_exportable(scene)
    def test_imported_collision_geometry_requires_writer(self):
        scene=SimpleNamespace(settings={'armor_surfaces':[{'provenance':'collision_obj'}]})
        with self.assertRaisesRegex(ValueError,'原生碰撞部件'):ensure_armor_exportable(scene)
    def test_tap_guard_runs_before_any_output(self):
        from tank_workshop.tap import export_tap
        scene=SimpleNamespace(settings={'armor_design':{'overrides':{'a':{'1':{'thickness':250}}}}})
        with self.assertRaisesRegex(ValueError,'原生碰撞部件'):export_tap(scene,None,'ussr','Host','NewTank','not-created')

if __name__=='__main__':unittest.main()
