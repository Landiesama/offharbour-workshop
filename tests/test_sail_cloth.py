import numpy as np
import unittest

from tank_workshop.sail_cloth import SailBinding, SailCloth, SailClothConfig, _upper_pins


def mesh():
    p = np.array([(x, y, 0.) for y in (8., 6., 4., 2., 0.) for x in (-4., -2., 0., 2., 4.)])
    triangles = []
    for row in range(4):
        for col in range(4):
            a = row * 5 + col
            triangles.extend(((a, a + 5, a + 1), (a + 1, a + 5, a + 6)))
    return p, np.array(triangles)


def binding():
    return SailBinding.from_mesh('Victory/main', *mesh())


class SailClothTests(unittest.TestCase):
    def test_pins_fixed_all_times_and_progress(self):
        b = binding()
        assert b.top_anchor_mask.sum() == 5
        for progress in (0., .1, .5, 1.):
            for time in (0., 1., 13.):
                frame = SailCloth(b).sample(time, progress, (7., 0., 12.))
                np.testing.assert_array_equal(frame.positions[b.top_anchor_mask], b.rest_positions[b.top_anchor_mask])


    def test_exact_rest_no_wind_and_no_mutation(self):
        points, triangles = mesh()
        original = points.copy()
        uv = np.zeros((len(points), 2))
        b = SailBinding.from_mesh('a', points, triangles, uvs=uv)
        points[:] = -100
        triangles[:] = 0
        uv[:] = 1
        np.testing.assert_array_equal(SailCloth(b).sample(1, 1, (0, 0, 0)).positions, original)
        np.testing.assert_array_equal(b.uvs, np.zeros_like(uv))
        np.testing.assert_array_equal(b.rest_positions, original)
        with self.assertRaises(ValueError):
            b.rest_positions.setflags(write=True)


    def test_topdown_front_and_monotonic_lower_envelope(self):
        b = binding()
        cloth = SailCloth(b)
        previous = np.full(len(b.rest_positions), np.inf)
        for progress in np.linspace(0, 1, 31):
            frame = cloth.sample(4, progress)
            assert np.all(frame.positions[:, 1] <= previous + 1e-12)
            assert np.all(frame.positions[:, 1] <= 8. + 1e-12)
            assert frame.positions[:, 1].min() >= 8. - progress * 8 - .1 - 1e-12
            previous = frame.positions[:, 1]
        # Top deployed rows retain rest height; unrevealed material stays at front.
        frame = cloth.sample(0, .5, (0, 0, 0))
        np.testing.assert_array_equal(frame.positions[b.rest_positions[:, 1] >= 4., 1], b.rest_positions[b.rest_positions[:, 1] >= 4., 1])
        assert np.all(frame.positions[:, 1] >= np.maximum(b.rest_positions[:, 1], 4.) - .1)


    def test_bundle_nonflat_and_narrow_not_disappeared(self):
        b = binding()
        frame = SailCloth(b).sample(0, 0, (0, 0, 0))
        assert 0 < np.ptp(frame.positions[:, 1]) <= .1 + 1e-12
        assert np.ptp(frame.positions[:, 2]) > .02
        assert np.ptp(frame.positions[:, 2]) < .5
        assert np.ptp(frame.positions[:, 0]) >= 8
        assert len(frame.positions) == len(b.rest_positions)


    def test_deterministic_independent_phase_and_wind_time_motion(self):
        b = binding()
        cloth = SailCloth(b)
        first = cloth.sample(1).positions
        np.testing.assert_array_equal(first, cloth.sample(1).positions)
        assert not np.allclose(first, cloth.sample(2).positions)
        assert not np.allclose(first, cloth.sample(1, wind=(0, 0, -6)).positions)
        assert not np.allclose(first, SailCloth(SailBinding.from_mesh('different-id', *mesh())).sample(1).positions)
        # A sail rotated 90 degrees still flutters in wind parallel to its surface.
        p, t = mesh()
        p[:, [0, 2]] = p[:, [2, 0]]
        other = SailCloth(SailBinding.from_mesh('jib', p, t))
        assert not np.allclose(other.sample(1).positions, other.sample(2).positions)


    def test_coincident_uv_seams_weld_pins_and_normals(self):
        p, t = mesh()
        p = np.vstack((p, p[0], p[12]))
        t = t.copy()
        t[t == 0] = 25
        t[5:][t[5:] == 12] = 26
        mask = np.zeros(len(p), dtype=bool)
        mask[:5] = True
        b = SailBinding.from_mesh('seams', p, t, mask)
        assert b.top_anchor_mask[25]
        for progress in (0., .4, 1.):
            frame = SailCloth(b).sample(2, progress)
            np.testing.assert_array_equal(frame.positions[0], frame.positions[25])
            np.testing.assert_array_equal(frame.positions[12], frame.positions[26])
            np.testing.assert_array_equal(frame.normals[12], frame.normals[26])


    def test_sloped_jib_upper_edge_pins(self):
        p = np.array(((0., 10., 0.), (4., 8., 0.), (8., 6., 0.), (4., 0., 0.), (4., 5., 0.)))
        t = np.array(((0, 4, 1), (1, 4, 2), (0, 3, 4), (4, 3, 2)))
        b = SailBinding.from_mesh('jib', p, t)
        np.testing.assert_array_equal(b.top_anchor_mask, (True, True, True, False, False))
        for progress in (0., .3, .6, 1.):
            f = SailCloth(b).sample(1, progress, (5, 0, 2))
            np.testing.assert_array_equal(f.positions[:3], p[:3])
            assert np.all(f.positions[:, 1] <= b._yard[b.weld_ids, 1] + 1e-12)


    def test_sparse_degenerate_and_isolated_normal_fallback(self):
        p, _ = mesh()
        for t in (np.empty((0, 3), dtype=np.int64), np.array(((0, 0, 0), (0, 5, 1)))):
            b = SailBinding.from_mesh('sparse', p, t, p[:, 1] == 8)
            for progress in (0., 1.):
                f = SailCloth(b).sample(0, progress)
                assert np.isfinite(f.positions).all() and np.isfinite(f.normals).all()
                np.testing.assert_allclose(np.linalg.norm(f.normals, axis=1), 1)


    def test_bad_inputs(self):
        p, t = mesh()
        for points, indices in ((p * np.nan, t), (p[:, :2], t), (p, t.astype(float)), (p, np.array(((0, 1, 999),))), (p, np.array(((-1, 0, 1),)))):
            with self.assertRaises(ValueError):
                SailBinding.from_mesh('x', points, indices)
        with self.assertRaises(ValueError):
            SailBinding.from_mesh('x', p, t, np.zeros(len(p), dtype=bool))
        with self.assertRaises(ValueError):
            SailBinding.from_mesh('x', p, t, np.ones(len(p)))
        with self.assertRaises(ValueError):
            SailClothConfig(flutter_m=-1)
        cloth = SailCloth(binding())
        for time, progress, wind in ((np.inf, 1, (0, 0, 0)), (0, -1, (0, 0, 0)), (0, 1.1, (0, 0, 0)), (0, 1, (0, np.nan, 0))):
            with self.assertRaises(ValueError):
                cloth.sample(time, progress, wind)


    def test_transverse_trapezoid_discards_stale_lower_corner_pins(self):
        # Wide lower edge corners fall on the old convex upper envelope and
        # were mistakenly treated as rigging anchors.
        rows = [(-3., -1.5, 0., 1.5, 3.),
                (-4., -2., 0., 2., 4.),
                (-5., -2.5, 0., 2.5, 5.)]
        positions = np.array([(x, y, 0.) for y, xs in zip((10., 5., 0.), rows) for x in xs])
        triangles = []
        for row in range(2):
            for col in range(4):
                a = row * 5 + col
                triangles.extend(((a, a + 5, a + 1), (a + 1, a + 5, a + 6)))
        triangles = np.asarray(triangles)
        # Reproduce the previously authored mask: it includes extreme lower
        # corners because they lie on the concave hull at their X coordinates.
        coordinate = positions[:, 0]
        legacy_mask = _upper_pins(positions, triangles, coordinate, 1e-7)
        assert legacy_mask[10] and legacy_mask[14]
        b = SailBinding.from_mesh('square/trapezoid', positions, triangles,
                                  legacy_mask, sail_kind='transverse_square')
        assert b.top_anchor_mask[:5].all()
        assert not b.top_anchor_mask[10] and not b.top_anchor_mask[14]
        furled = SailCloth(b).sample(0., 0., (0., 0., 6.)).positions
        assert furled[10, 1] > positions[10, 1]
        assert furled[14, 1] > positions[14, 1]
        np.testing.assert_array_equal(furled[b.top_anchor_mask], positions[b.top_anchor_mask])

    def test_transverse_square_has_width_scaled_visible_belly(self):
        points, triangles = mesh()
        # Scale the panel to a realistic square-sail span while retaining the
        # same regular topology. The default six-metre wind should yield a
        # metre-scale middle-panel belly, not a barely-visible edge flutter.
        points[:, 0] *= 3.0
        b = SailBinding.from_mesh('wide square', points, triangles,
                                  sail_kind='transverse_square')
        frame = SailCloth(b).sample(0., 1., (0., 0., 6.))
        middle = np.flatnonzero((np.abs(points[:, 0]) < 1e-9) & (points[:, 1] == 4.))
        assert len(middle) == 1
        belly = float(np.linalg.norm(frame.positions[middle[0]] - points[middle[0]]))
        assert belly > 1.0, belly
        # The yard remains fixed while the body is driven by pressure.
        np.testing.assert_array_equal(frame.positions[b.top_anchor_mask], points[b.top_anchor_mask])

    def test_pressure_peak_centres_on_skewed_trapezoid_rows(self):
        # A skewed, widening sail must use each row's centre, not the global
        # bounding box centre. Disable flutter to measure pressure alone.
        points = []
        for depth in np.linspace(0., 10., 21):
            centre = .4 * depth
            half_width = 3. + .2 * depth
            points.extend((centre + half_width * x, 10. - depth, 0.)
                          for x in np.linspace(-1., 1., 11))
        points = np.asarray(points)
        triangles = []
        for row in range(20):
            for col in range(10):
                a = row * 11 + col
                triangles.extend(((a, a + 11, a + 1), (a + 1, a + 11, a + 12)))
        b = SailBinding.from_mesh('skewed square', points, np.asarray(triangles),
                                  sail_kind='transverse_square')
        cloth = SailCloth(b, SailClothConfig(flutter_m=0.))
        frame = cloth.sample(0., 1., (0., 0., 6.))
        delta = np.abs((frame.positions - points) @ b._normal)
        peak = int(delta.argmax())
        self.assertAlmostEqual((10. - points[peak, 1]) / 10., .5)
        self.assertEqual(peak % 11, 5)
        np.testing.assert_allclose(delta.reshape(21, 11)[:, 5],
                                   delta.reshape(21, 11)[::-1, 5], atol=1e-12)
        np.testing.assert_allclose(delta.reshape(21, 11),
                                   delta.reshape(21, 11)[:, ::-1], atol=1e-12)
        # The loose lower edge can flutter, but has no pressure maximum.
        np.testing.assert_allclose(delta[-11:], 0., atol=1e-12)
        np.testing.assert_array_equal(frame.positions[b.top_anchor_mask], points[b.top_anchor_mask])

    def test_split_disjoint_sails_and_uv_seams(self):
        from tank_workshop.sail_cloth import split_connected_sails
        points = np.array(((0., 3., 0.), (1., 3., 0.), (0., 0., 0.),
                           (0., 3., 0.), (1., 0., 0.),
                           (10., 3., 0.), (11., 3., 0.), (10., 0., 0.),
                           (99., 99., 99.)))
        triangles = np.array(((5, 6, 7), (0, 1, 2), (3, 2, 4)))
        components = split_connected_sails(points, triangles)
        assert len(components) == 2
        np.testing.assert_array_equal(components[0].vertex_indices, (0, 1, 2, 3, 4))
        np.testing.assert_array_equal(components[0].triangle_indices, (1, 2))
        for component in components:
            np.testing.assert_array_equal(component.vertex_indices[component.triangles], triangles[component.triangle_indices])
        assert split_connected_sails(points, np.empty((0, 3), dtype=int)) == ()
        with self.assertRaises(ValueError):
            split_connected_sails(points, np.array(((0, 1, 9),)))



if __name__ == "__main__":
    unittest.main()
