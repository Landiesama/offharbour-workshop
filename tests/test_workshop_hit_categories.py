"""Synthetic regressions for native hit categories and cached project migration."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

from tank_workshop.hit_categories import (classify_hit_surface, migrate_hit_categories,
                                         derive_face_behaviors, hit_behavior)
from tank_workshop.havok_mesh import load_vehicle_havok_surfaces


def surface(name='s_gun', role='gun', count=4, **extra):
    data = dict(id=role+':native:1:0', role=role, provenance='havok',
                shape_name=name, indices=[[0, 1, 2] for _ in range(count)],
                armor_types=['armor']*count, thickness=[25.0]*count,
                armor_properties={'vehicleDamageFactor': '0'},
                metadata={'original': {'values': [1, 2]}})
    data.update(extra)
    return data


class HitCategoryTests(unittest.TestCase):
    def test_confirmed_names_require_exact_role_and_havok(self):
        for role, name, module in [('chassis', 's_leftTrack', 'track_left'),
                                   ('chassis', 's_rightTrack', 'track_right'),
                                   ('gun', 's_gun', 'gun'),
                                   ('gun', 's_gunBreech', 'gun_breech')]:
            with self.subTest(name=name):
                value = classify_hit_surface(surface(name, role))
                self.assertEqual(value['category'], 'special_module')
                self.assertEqual(value['module_kind'], module)
                self.assertEqual(value['classification_source'], 'native_body_name')
                self.assertFalse(value['vehicle_hp_damage'])
                self.assertTrue(value['module_damage'])
                self.assertTrue(value['collidable'])
                self.assertEqual(classify_hit_surface(surface(name, 'hull'))['category'], 'armor')
                self.assertEqual(classify_hit_surface(surface(name, role, provenance='visual'))['category'], 'armor')

    def test_component_role_alone_never_makes_armor_a_module(self):
        # Wheeled chassis and gun mounts carry real s_armor_* plates.
        for role in ('gun', 'chassis', 'hull'):
            value = classify_hit_surface(surface('s_armor_1', role))
            self.assertEqual(value['category'], 'armor')
            self.assertTrue(value['vehicle_hp_damage'])
            self.assertEqual(value['classification_source'], 'editor_default')
        spaced = classify_hit_surface(surface('s_armor_1', 'gun', armor_types=['spaced']*4))
        self.assertEqual(spaced['category'], 'spaced')
        self.assertEqual(spaced['classification_source'], 'existing_explicit_spaced')
        for name in ('gun', 's_gun_decor', 'S_gun', 's_track', None):
            sample = surface(name, 'hull')
            sample['name'] = 'gun / s_gun'
            self.assertEqual(classify_hit_surface(sample)['category'], 'armor')

    def test_explicit_role_argument_and_cached_metadata(self):
        cached = surface()
        cached.pop('shape_name')
        cached.pop('role')
        cached['metadata']['shape_name'] = 's_gun'
        self.assertEqual(classify_hit_surface(cached)['module_kind'], 'gun')
        self.assertEqual(classify_hit_surface(cached, 'hull')['category'], 'armor')

    def test_migration_preserves_face_overrides_and_thickness_only_default(self):
        original = surface()
        overrides = {original['id']: {'0': {'armor_type': 'armor'},
                                     '1': {'armor_type': 'spaced'},
                                     '2': {'armor_type': 'special_module'},
                                     '3': {'thickness': 42.0}}}
        before, override_before = deepcopy(original), deepcopy(overrides)
        migrated = migrate_hit_categories([original], overrides)
        result = migrated[0]
        self.assertIsInstance(migrated, list)
        self.assertEqual(result['armor_types'], ['armor', 'spaced', 'special_module', 'special_module'])
        self.assertEqual(result['thickness'], [25.0, 25.0, 25.0, 42.0])
        self.assertEqual(result['armor_properties'], before['armor_properties'])
        for kind, flags in zip(result['armor_types'], result['face_behaviors']):
            self.assertEqual(flags, hit_behavior(kind, 'gun'))
        self.assertEqual(original, before)
        self.assertEqual(overrides, override_before)
        result['metadata']['original']['values'].append(3)
        self.assertEqual(original, before)
        self.assertEqual(migrate_hit_categories(migrated, overrides)[0]['armor_types'], result['armor_types'])

    def test_migration_retains_existing_spaced_and_special_faces(self):
        original = surface(armor_types=['armor', 'spaced', 'special_module', 'armor'])
        result = migrate_hit_categories([original])[0]
        self.assertEqual(result['armor_types'], ['special_module', 'spaced', 'special_module', 'special_module'])
        self.assertEqual(result['thickness'], original['thickness'])
        self.assertEqual(result['metadata'], original['metadata'])

    def test_derived_behavior_replaces_stale_face_metadata(self):
        original = surface(armor_types=['armor', 'spaced', 'special_module', 'armor'], module_kind='gun',
                           face_behaviors=[{'vehicle_hp_damage': True}]*4)
        result = derive_face_behaviors([original])[0]
        self.assertEqual(result['face_behaviors'][2], hit_behavior('special_module', 'gun'))
        self.assertIsNone(result['face_behaviors'][0]['module_kind'])
        self.assertEqual(original['face_behaviors'][2], {'vehicle_hp_damage': True})

    def test_loader_classifies_native_body_without_changing_resistance(self):
        mesh = dict(positions=np.array([[0,0,0],[1,0,0],[0,1,0]]),
                    indices=np.array([[0,1,2]]), shape_name='s_gun', armor_key='gun',
                    body_item=1, body_ordinal=0, body_material_id=7, body_matrix=np.eye(4).tolist())
        shield = dict(mesh, shape_name='s_armor_1', armor_key='armor_1', body_ordinal=1)
        decoded = dict(meshes=[mesh, shield], source='native/Gun.havok', geometry_decoded=True,
                       writer_available=False)
        scene = SimpleNamespace(settings={'native_parts': [{'role':'gun', 'model':'native/Gun.model'}]}, nodes={})
        armor = {'gun': {'thickness': 30., 'properties': {'vehicleDamageFactor':'0'}},
                 'armor_1': {'thickness': 120., 'properties': {}}}
        with patch('tank_workshop.havok_mesh.read_collision_model', return_value=decoded), \
             patch('tank_workshop.havok_mesh._part_armor', return_value=armor):
            surfaces, report = load_vehicle_havok_surfaces(scene, object())
        self.assertEqual(surfaces[0]['armor_types'], ['special_module'])
        self.assertEqual(surfaces[0]['thickness'], [30.])
        self.assertEqual(surfaces[0]['armor_properties'], armor['gun']['properties'])
        self.assertEqual(surfaces[1]['armor_types'], ['armor'])
        self.assertEqual(report['category_counts'], {'armor':1, 'spaced':0, 'special_module':1})
        self.assertEqual(report['face_category_counts'], report['category_counts'])
        self.assertFalse(report['writer_available'])


if __name__ == '__main__':
    unittest.main()
