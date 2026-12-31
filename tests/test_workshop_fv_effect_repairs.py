import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from tank_workshop.exporter import node_export_normal_sign
from tank_workshop.gun_effect_installation import synchronize_loose_gun_effects,REGISTRY


class FVEffectTests(unittest.TestCase):
    def test_only_baked_skinned_gun_changes_default_sign(self):
        scene=SimpleNamespace(settings={'export_normal_sign':-1})
        node=SimpleNamespace(settings={'preserve_native_normals':True,'native_preview_type':'skinned_rest_mesh','source_role':'gun','source_vehicle':'GB48_FV215b_183'})
        self.assertEqual(node_export_normal_sign(node,scene),-1)
        node.settings['source_role']='hull';self.assertEqual(node_export_normal_sign(node,scene),1)
        node.settings['source_role']='gun';node.settings['static_export_normal_sign']=1
        self.assertEqual(node_export_normal_sign(node,scene),1)

    def test_missing_private_effect_added_to_actual_loose_registry(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);loose=root/'res_mods'/'version'/REGISTRY;loose.parent.mkdir(parents=True)
            original=b'<root><stock><effects/></stock></root>';loose.write_bytes(original)
            package=root/'test.wotmod'
            with zipfile.ZipFile(package,'w') as archive:
                archive.writestr('res/'+REGISTRY,'<root><shot_TW_test><effects><shotSound><wwsoundPC>wpn_huge_PC</wwsoundPC><wwsoundNPC>wpn_huge_NPC</wwsoundNPC></shotSound></effects></shot_TW_test></root>')
            result=synchronize_loose_gun_effects(package,root,'version',root/'backups')
            self.assertTrue(result['updated']);self.assertIn(b'shot_TW_test',loose.read_bytes())
            self.assertIn(b'stock',loose.read_bytes());self.assertEqual(Path(result['backup']).read_bytes(),original)
            self.assertFalse(synchronize_loose_gun_effects(package,root,'version',root/'backups')['updated'])


if __name__=='__main__':unittest.main()
