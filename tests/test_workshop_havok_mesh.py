"""Real-client read-only collision regression and malformed-input checks."""
from pathlib import Path
import struct
import unittest
import numpy as np
from tank_workshop.havok_mesh import (_Cursor, TagMeshReader, collision_reference,
    decode_havok_mesh, load_vehicle_havok_surfaces)
from tank_workshop.core import Scene, Node
from tank_workshop.vehicles import ClientSources
from tank_workshop.component_library import list_vehicle_parts


class HavokMeshInputTests(unittest.TestCase):
    def test_collision_reference_is_explicit_sibling_not_visual(self):
        self.assertEqual(collision_reference('vehicles/russian/R45_IS-7/normal/lod0/Hull.model'),
                         'vehicles/russian/R45_IS-7/collision_client/Hull.havok')
        self.assertEqual(collision_reference('vehicles/a/collision_client/Gun_01.model'),
                         'vehicles/a/collision_client/Gun_01.havok')
        for bad in ('../Hull.model','C:/Hull.model','vehicles/a/Hull.visual_processed','Hull.model'):
            with self.assertRaises(ValueError): collision_reference(bad)

    def test_invalid_tagfile_raises_instead_of_mesh_fabrication(self):
        for raw in (b'',b'not havok',struct.pack('>I',8)+b'TAG0'):
            with self.assertRaises((ValueError,KeyError)): decode_havok_mesh(raw)

    def test_packed_integer_bounds_and_multibyte(self):
        self.assertEqual(_Cursor(bytes([0x81,0x23])).get(),0x123)
        self.assertEqual(_Cursor(bytes([0xc1,0x23,0x45])).get(),0x12345)
        with self.assertRaises(ValueError): _Cursor(b'\x81').get()
        with self.assertRaises(ValueError): _Cursor(b'\xff').get()


@unittest.skipUnless(Path('H:/WOT_DEV/res/packages/scripts.pkg').is_file(),'read-only client fixture absent')
class ActualHavokMeshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = ClientSources('H:/WOT_DEV')
        cls.parts = list_vehicle_parts(cls.sources,'ussr','R45_IS-7')

    def test_body_graph_and_real_armor_names(self):
        raw,_ = self.sources.read('vehicles/russian/R45_IS-7/collision_client/Hull.havok')
        reader = TagMeshReader(raw)
        report = reader.decode()
        self.assertEqual(report['sdk_version'],'20200200')
        self.assertEqual(report['errors'],[])
        self.assertEqual(len(report['meshes']),17)
        names = {m['armor_key'] for m in report['meshes']}
        self.assertEqual(names,{f'armor_{i}' for i in range(1,17)}|{'surveyingDevice'})
        for mesh in report['meshes']:
            self.assertTrue(np.isfinite(mesh['positions']).all())
            self.assertLess(mesh['indices'].max(),len(mesh['positions']))
            self.assertEqual(len(mesh['indices']),len(mesh['primitive_ids']))
        # A corrupt explicit ITEM pointer must be surfaced, never silently remapped.
        bodies = reader.bodies()
        bad = bytearray(raw)
        shape = reader.items[bodies[0]['shape_item']]
        data_start = raw.find(b'DATA')+4
        struct.pack_into('<I',bad,data_start+shape['offset']+28,0xffffffff)
        damaged = TagMeshReader(bytes(bad)).decode()
        self.assertTrue(damaged['errors'])

    def test_surfaces_use_body_name_thickness_and_world_matrix(self):
        scene = Scene();scene.settings['native_parts'] = self.parts
        hull = next(p for p in self.parts if p['role']=='hull')
        parent = Node('parent',position=[2,3,4]);scene.nodes[parent.uuid]=parent
        node = Node('hull',parent=parent.uuid,position=[1,2,3],
                    settings={'source_resource_model':hull['model']})
        scene.nodes[node.uuid]=node
        surfaces,report = load_vehicle_havok_surfaces(scene,self.sources)
        self.assertEqual(len(surfaces),36)
        self.assertFalse(report['writer_available'])
        self.assertTrue(all(not d.get('errors') for d in report['details']))
        target = next(x for x in surfaces if x['name']=='hull / s_armor_1')
        self.assertEqual(set(target['thickness']),{150.0})
        self.assertEqual(set(target['material_ids']),{0})
        self.assertEqual(target['provenance'],'havok')
        np.testing.assert_allclose(np.asarray(target['matrix'])[:3,3],[3,5,7])
        survey = next(x for x in surfaces if x['name']=='hull / s_surveyingDevice')
        self.assertEqual(set(survey['thickness']),{None})
        # vehicleDamageFactor=0 is retained, not interpreted as spaced armor.
        shield = next(x for x in surfaces if x['name']=='hull / s_armor_14')
        self.assertEqual(shield['armor_properties']['vehicleDamageFactor'],'0')
        self.assertEqual(set(shield['armor_types']),{'armor'})

    def test_actual_obj261_gun_is_collision_not_appearance(self):
        gun = next(p for p in list_vehicle_parts(self.sources,'ussr','R52_Object_261') if p['role']=='gun')
        scene=Scene();scene.settings['native_parts']=[gun]
        surfaces,report=load_vehicle_havok_surfaces(scene,self.sources)
        self.assertTrue(surfaces)
        self.assertFalse(any(d.get('errors') or d.get('error') for d in report['details']))
        self.assertTrue(all(x['source'].endswith('/collision_client/Gun_01.havok') for x in surfaces))
        self.assertTrue(all(x['provenance']=='havok' for x in surfaces))


if __name__=='__main__': unittest.main()
