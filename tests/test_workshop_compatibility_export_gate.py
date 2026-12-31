"""Export API must execute preflight and verify the planned installation."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import tests.test_workshop_vehicles as vehicle_fixtures
import tests.test_workshop_tap as tap_fixtures
import tests.test_workshop_native_assembly as native_fixtures
from tank_workshop.tap import export_tap


class CompatibilityExportGateTests(unittest.TestCase):
    def test_corrupt_installed_package_stops_before_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            source,_=vehicle_fixtures.VehicleTests().fixture(root/'client')
            bad=source.root/'mods'/'2.3.1.2'/'bad.wotmod'
            bad.parent.mkdir(parents=True);bad.write_bytes(b'not zip')
            out=root/'out'
            with self.assertRaisesRegex(ValueError,'导出前兼容性检查未通过'):
                export_tap(tap_fixtures.TapTests().rig(1),source,'uk','Host','GateCar',out,bind=False)
            self.assertFalse(out.exists())

    def test_native_preflight_also_runs_before_any_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sources,scene,_=native_fixtures.NativeAssemblyTests().fixture(root/'client')
            error=ValueError('导出前兼容性检查未通过：fixture')
            with patch('tank_workshop.compatibility_check.preflight_export',side_effect=error),patch('tank_workshop.native_assembly.export_native_vehicle') as build:
                with self.assertRaisesRegex(ValueError,'fixture'):
                    export_tap(scene,sources,'ussr','Host','NativeGate',root/'out')
                build.assert_not_called()
            self.assertFalse((root/'out').exists())

    def test_failed_final_check_never_promotes_installable_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sources,_=vehicle_fixtures.VehicleTests().fixture(root/'client')
            blocked={'status':'blocked','errors':[{'message':'unresolved collision'}]}
            out=root/'out'
            with patch('tank_workshop.compatibility_check.verify_delivery_compatibility',return_value=blocked),patch('tank_workshop.delivery.converge_delivery') as promote:
                with self.assertRaisesRegex(ValueError,'unresolved collision'):
                    export_tap(tap_fixtures.TapTests().rig(1),sources,'uk','Host','FinalGate',out,bind=False)
                promote.assert_not_called()
            self.assertFalse((out/'FinalGate.wotmod').exists())

    def test_success_records_checks_and_one_final_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sources,_=vehicle_fixtures.VehicleTests().fixture(root/'client')
            out=root/'out'
            report=export_tap(tap_fixtures.TapTests().rig(1),sources,'uk','Host','CheckedCar',out,bind=False)
            self.assertEqual(report['compatibility_preflight']['status'],'checked')
            self.assertEqual(report['compatibility_check']['status'],'ready')
            self.assertTrue(report['delivery']['compatibility_checked'])
            self.assertEqual(report['compatibility_check']['install'],report['delivery']['install'])
            self.assertEqual([p.name for p in out.glob('*.wotmod')],['CheckedCar.wotmod'])
            saved=json.loads((out/'debug'/'compatibility_check.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['proposed_installation']['status'],'ready')
            self.assertEqual(saved['proposed_installation']['install'],str(out.resolve()/'CheckedCar.wotmod'))

    def test_native_success_records_same_gate(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sources,scene,_=native_fixtures.NativeAssemblyTests().fixture(root/'client')
            out=root/'out';report=export_tap(scene,sources,'ussr','Host','NativeChecked',out,display_name='Native Checked',level=10,vehicle_class='heavyTank')
            self.assertEqual(report['compatibility_check']['status'],'ready')
            self.assertTrue(report['delivery']['compatibility_checked'])
            self.assertTrue((out/'debug'/'compatibility_check.json').is_file())


if __name__=='__main__':unittest.main()
