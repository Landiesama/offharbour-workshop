"""Every physics leaf found in the stock vehicle corpus must be classifiable."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from tank_workshop.scaled_chassis import (KEEP_TAGS, LENGTH_TAGS, PHYSICS_ROOTS,
                                          classify_physics_leaf)

# Tags actually present in stock vehicle chassis physics blocks (whole-corpus scan).
CORPUS_PRESERVED = {
    'modelsSet': 'preserve_name',
    'secSegmentModel': 'preserve_name',
    'from': 'preserve_name',
    'to': 'preserve_name',
    'affectedWheelsTemplate': 'preserve_name',
    'backmostGroundWheelName': 'preserve_name',
    'frontmostGroundWheelName': 'preserve_name',
    'isGroudGroup': 'preserve_flag',
    'torsionStiffness': 'preserve_coefficient',
    'stretchToBreakPerSegment': 'preserve_coefficient',
    'leadingWheelSyncAngle': 'preserve_coefficient',
    'hullCollider': 'preserve_empty',
}
CORPUS_SCALED = ('point', 'radius', 'minOffset', 'trackThickness', 'segmentLength',
                 'groupRadius', 'groupInnerOffset', 'groupOuterOffset', 'lengthwiseSpringLength',
                 'widthwiseSpringLength', 'boxCollider', 'wheelRadius')


class PhysicsLeafClassificationTests(unittest.TestCase):
    def test_stock_name_flag_and_coefficient_tags_are_preserved(self):
        for tag, action in CORPUS_PRESERVED.items():
            path = '/tracks[0]/trackPair[0]/trackDebris[0]/physicalParams[0]/hullCollider[1]/' + tag + '[0]'
            self.assertEqual(classify_physics_leaf(path, tag), action, tag)
            self.assertIn(tag, KEEP_TAGS)

    def test_metre_fields_still_scale(self):
        for tag in CORPUS_SCALED:
            path = '/tracks[0]/trackPair[0]/trackDebris[0]/physicalParams[0]/' + tag + '[0]'
            self.assertEqual(classify_physics_leaf(path, tag), 'scale', tag)

    def test_models_set_under_track_debris_is_never_treated_as_length(self):
        path = '/tracks[0]/trackPair[0]/trackDebris[0]/physicalParams[0]/hullCollider[1]/modelsSet[0]'
        self.assertEqual(classify_physics_leaf(path, 'modelsSet'), 'preserve_name')

    def test_unseen_tag_still_fails_closed(self):
        self.assertEqual(classify_physics_leaf('/tracks[0]/someBrandNewField[0]', 'someBrandNewField'),
                         'unknown')

    def test_physics_roots_cover_track_and_wheel_graphs(self):
        for root in ('tracks', 'wheels', 'groundNodes', 'trackNodes', 'splineDesc',
                     'physicalTracks', 'trackThickness'):
            self.assertIn(root, PHYSICS_ROOTS)


if __name__ == '__main__':
    unittest.main()
