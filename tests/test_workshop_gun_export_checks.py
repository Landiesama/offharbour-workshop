import tempfile
import unittest
from pathlib import Path
from tank_workshop.gun_export_checks import check_vehicle_guns,REGISTRY

VEHICLE='scripts/item_defs/vehicles/uk/Fv4201183.xml'
GUNS='scripts/item_defs/vehicles/uk/components/guns.xml'


def fixture():
    gun='<Gun_Fv4201183_Main>shared<effects>shot_TW_test</effects><models><undamaged>gun.model</undamaged></models></Gun_Fv4201183_Main>'
    return {VEHICLE:('<root><turrets0><turret><guns>'+gun+'</guns></turret></turrets0></root>').encode(),
            GUNS:b'<root><ids><Gun_Fv4201183_Main>123</Gun_Fv4201183_Main></ids><shared><Gun_Fv4201183_Main><effects>shot_TW_test</effects></Gun_Fv4201183_Main></shared></root>',
            REGISTRY:b'<root><shot_TW_test><effects><pixie><file>particles/test.eff</file><position>HP_gunFire</position></pixie><shotSound><wwsoundPC>wpn_huge_PC</wwsoundPC><wwsoundNPC>wpn_huge_NPC</wwsoundNPC></shotSound></effects></shot_TW_test></root>',
            'particles/test.effbin':b'compiled',
            'gun.model':b'<root><nodefullVisual>gun</nodefullVisual></root>',
            'gun.visual_processed':b'<root><node><identifier>HP_gunFire</identifier></node></root>'}


class GunExportChecksTests(unittest.TestCase):
    def check(self,files,**kw):return check_vehicle_guns(files.__getitem__,VEHICLE,**kw)

    def test_fixed_shared_chain_and_compiled_particle_pass(self):
        findings=self.check(fixture())
        self.assertEqual({f.code for f in findings},{'gun.shared_installation','gun.effect_resolution','gun.shot_sound','gun.particle_resource','gun.muzzle_nodes'})
        self.assertTrue(all(f.status=='pass' for f in findings))

    def test_old_inline_path_is_blocked(self):
        files=fixture();files[VEHICLE]=files[VEHICLE].replace(b'>shared<',b'><')
        self.assertTrue(any(f.code=='gun.shared_installation' and f.status=='fail' for f in self.check(files)))

    def test_missing_shared_definition_or_duplicate_id_is_blocked(self):
        for change in (lambda raw:raw.replace(b'<shared>',b'<other>').replace(b'</shared>',b'</other>'),
                       lambda raw:raw.replace(b'</ids>',b'<Gun_Fv4201183_Main>124</Gun_Fv4201183_Main></ids>')):
            files=fixture();files[GUNS]=change(files[GUNS])
            self.assertEqual(self.check(files)[0].status,'fail')

    def test_missing_effect_sound_particle_and_muzzle_are_reported(self):
        cases=[(REGISTRY,b'<root/>','gun.effect_resolution'),
               (REGISTRY,fixture()[REGISTRY].replace(b'<wwsoundPC>wpn_huge_PC</wwsoundPC>',b''),'gun.shot_sound'),
               ('gun.visual_processed',b'<root><node><identifier>Gun</identifier></node></root>','gun.muzzle_nodes')]
        for resource,raw,code in cases:
            files=fixture();files[resource]=raw
            self.assertTrue(any(f.code==code and f.status=='fail' for f in self.check(files)))
        files=fixture();del files['particles/test.effbin']
        self.assertTrue(any(f.code=='gun.particle_resource' and f.status=='fail' for f in self.check(files)))

    def test_loose_shadow_missing_matching_and_collision(self):
        files=fixture()
        with tempfile.TemporaryDirectory() as folder:
            loose=Path(folder)/'gun_effects.xml';loose.write_bytes(b'<root/>')
            result=self.check(files,loose_registry=loose)
            self.assertTrue(any(f.code=='gun.loose_shadow' and f.status=='warning' for f in result))
            loose.write_bytes(files[REGISTRY]);self.assertTrue(all(f.status=='pass' for f in self.check(files,loose_registry=loose)))
            loose.write_bytes(files[REGISTRY].replace(b'wpn_huge_PC',b'other'))
            self.assertTrue(any(f.code=='gun.loose_collision' and f.status=='fail' for f in self.check(files,loose_registry=loose)))

    def test_diagnostic_entrypoint_includes_gun_rules(self):
        from tank_workshop.load_diagnostics import diagnose_template
        files=fixture();files[VEHICLE]=files[VEHICLE].replace(b'>shared<',b'><')
        class Sources:
            def read(self,rel):
                if rel not in files:raise FileNotFoundError(rel)
                return files[rel],'test'
        result=diagnose_template(Sources(),VEHICLE)
        self.assertTrue(any(f.code=='gun.shared_installation' and f.status=='fail' for f in result))


if __name__=='__main__':unittest.main()
