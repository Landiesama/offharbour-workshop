"""Door travel gates main-gear travel, with reversible smooth timing."""
import unittest
from copy import deepcopy
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.landing_gear import (prepare_landing_gear, enable_gear_sequence,
    assembly_progress, sequence_duration, preview_matrices, validate_landing_gear)
from tests.test_workshop_landing_gear_editor import fixture

class LandingGearSequenceTests(unittest.TestCase):
    def setUp(self):
        self.scene=prepare_landing_gear(fixture())
        enable_gear_sequence(self.scene)
        self.registry=validate_landing_gear(self.scene)
        self.main=next(a for a in self.registry['assemblies'] if a['label']=='主支柱')
        self.door=next(a for a in self.registry['assemblies'] if a['label']=='舱门2')

    def trigger(self):
        low,high=0.,1.
        for _ in range(60):
            mid=(low+high)/2
            if assembly_progress(self.registry,self.door,mid)<.6:low=mid
            else:high=mid
        return (low+high)/2

    def test_main_stays_at_base_until_actual_door_travel_is_sixty_percent(self):
        trigger=self.trigger()
        self.assertAlmostEqual(assembly_progress(self.registry,self.door,trigger),.6,places=12)
        self.assertAlmostEqual(assembly_progress(self.registry,self.main,trigger),0.,places=12)
        for t in np.linspace(0.,trigger,30):
            self.assertAlmostEqual(assembly_progress(self.registry,self.main,t),0.,places=12)
            matrices=preview_matrices(self.scene,t)
            np.testing.assert_allclose(matrices[self.main['pivot_id']],self.scene.world_matrix(self.main['pivot_id']),atol=1e-10)
        self.assertGreater(assembly_progress(self.registry,self.main,trigger+.01),0.)

    def test_main_and_door_have_same_travel_duration_and_speed_curve(self):
        duration=sequence_duration(self.registry)
        delay_seconds=duration-4.
        self.assertAlmostEqual(duration,6.268275691410147,places=8)
        for seconds in np.linspace(0.,4.,20):
            door=assembly_progress(self.registry,self.door,seconds/duration)
            main=assembly_progress(self.registry,self.main,(seconds+delay_seconds)/duration)
            self.assertAlmostEqual(main,door,places=12)

    def test_retraction_is_reverse_and_main_is_fully_stowed_before_last_door_travel(self):
        trigger=self.trigger()
        self.assertEqual(assembly_progress(self.registry,self.door,1.),1.)
        self.assertEqual(assembly_progress(self.registry,self.main,1.),1.)
        self.assertAlmostEqual(assembly_progress(self.registry,self.main,trigger),0.,places=12)
        self.assertAlmostEqual(assembly_progress(self.registry,self.door,trigger),.6,places=12)
        self.assertEqual(assembly_progress(self.registry,self.main,0.),0.)
        self.assertEqual(assembly_progress(self.registry,self.door,0.),0.)
        self.assertEqual(assembly_progress(self.registry,self.door,.9),1.)
        self.assertLess(assembly_progress(self.registry,self.main,.9),1.)

    def test_bilateral_progress_and_endpoints_are_preserved_without_accumulation(self):
        before=deepcopy(self.scene.nodes)
        end=preview_matrices(self.scene,1.)
        plain=deepcopy(self.scene);plain.settings['fixed_wing']['landing_gear'].pop('sequence')
        for uid,matrix in preview_matrices(plain,1.).items():np.testing.assert_allclose(end[uid],matrix,atol=1e-10)
        for t in (0.,.1,.8,1.,.5,0.):
            preview_matrices(self.scene,t)
            for label in ('主支柱','舱门2','舱门3'):
                pair=[a for a in self.registry['assemblies'] if a['label']==label]
                self.assertEqual(assembly_progress(self.registry,pair[0],t),assembly_progress(self.registry,pair[1],t))
        self.assertEqual(self.scene.nodes,before)

    def test_invalid_timing_rejected(self):
        for threshold in (-.1,0.,1.,float('nan'),True):
            self.registry['sequence']['door_open_before_main']=threshold
            with self.assertRaises(ValueError):validate_landing_gear(self.scene)

    def test_outer_doors_can_open_120_without_changing_main_endpoint_or_sequence(self):
        before=preview_matrices(self.scene,1.)
        for assembly in self.registry['assemblies']:
            if assembly['label']=='舱门2':
                assembly['deploy_degrees']=120. if assembly['side']=='l' else -120.
        validate_landing_gear(self.scene)
        after=preview_matrices(self.scene,1.)
        for assembly in self.registry['assemblies']:
            uid=assembly['pivot_id']
            if assembly['label']=='舱门2':
                base=np.array(assembly['base_local_matrix'])
                relative=np.linalg.inv(base)@after[uid]
                angle=np.degrees(np.arctan2(relative[1,0],relative[0,0]))
                self.assertAlmostEqual(angle,assembly['deploy_degrees'],places=10)
            else:
                np.testing.assert_allclose(before[uid],after[uid],atol=1e-10)
        trigger=self.trigger()
        self.assertAlmostEqual(assembly_progress(self.registry,self.door,trigger)*120.,72.,places=10)
        self.assertAlmostEqual(assembly_progress(self.registry,self.main,trigger),0.,places=12)
        for bad in (0.,float('nan'),float('inf'),181.,True):
            self.door['deploy_degrees']=bad
            with self.assertRaises(ValueError):validate_landing_gear(self.scene)

if __name__=='__main__':unittest.main()
