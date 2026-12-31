"""DDS validation uses Pillow's independent BC decoder, never our encoder math."""
import io
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np
from PIL import Image

from tank_workshop.dds import inspect_dds, write_dds


class DDSTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "texture.dds"

    def write(self, pixels, **kwargs):
        report = write_dds(self.path, pixels, **kwargs)
        return report, self.path.read_bytes()

    def decode(self, data):
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            return np.array(image.convert("RGBA"))

    def decode_level(self, data, level):
        info = inspect_dds(data)["levels"][level]
        # Present a selected mip as an independent single-level DDS to Pillow.
        header = bytearray(data[:128])
        struct.pack_into("<I", header, 8, 0x81007)
        struct.pack_into("<II", header, 12, info["height"], info["width"])
        struct.pack_into("<I", header, 20, info["size"])
        struct.pack_into("<I", header, 28, 1)
        struct.pack_into("<I", header, 108, 0x1000)
        return self.decode(bytes(header) + data[info["offset"]:info["offset"] + info["size"]])

    def test_constant_images_decode_with_stable_endpoints(self):
        for compression in ("DXT1", "DXT5"):
            for color in ((0, 0, 0, 255), (255, 255, 255, 255),
                          (31, 78, 191, 255), (255, 0, 0, 255)):
                with self.subTest(compression=compression, color=color):
                    report, data = self.write(Image.new("RGBA", (4, 4), color),
                                              compression=compression)
                    for level in range(report["mip_count"]):
                        decoded = self.decode_level(data, level)
                        np.testing.assert_allclose(decoded[:, :, :3],
                                                   np.broadcast_to(color[:3], decoded[:, :, :3].shape), atol=5)
                        np.testing.assert_array_equal(decoded[:, :, 3], 255)
                    # Constant endpoint words remain equal: no arbitrary perturbation.
                    start = 128 if compression == "DXT1" else 136
                    self.assertEqual(data[start:start + 2], data[start + 2:start + 4])

    def test_bc3_constant_alpha_is_exact_including_zero(self):
        for alpha in (0, 1, 37, 125, 254, 255):
            with self.subTest(alpha=alpha):
                pixels = np.full((5, 7, 4), [31, 78, 191, alpha], dtype=np.uint8)
                info, data = self.write(pixels)
                for level in range(info["mip_count"]):
                    decoded = self.decode_level(data, level)
                    np.testing.assert_array_equal(decoded[:, :, 3], alpha)
                    np.testing.assert_allclose(decoded[:, :, :3],
                                               np.broadcast_to([31, 78, 191], decoded[:, :, :3].shape), atol=5)

    def test_bc3_alpha_gradient_and_eight_entry_palette(self):
        pixels = np.full((4, 4, 4), 255, dtype=np.uint8)
        pixels[:, :, 3] = np.arange(16, dtype=np.uint8).reshape(4, 4) * 17
        _, data = self.write(pixels, mipmaps=False)
        alpha = self.decode(data)[:, :, 3].astype(int)
        self.assertLessEqual(np.abs(alpha - pixels[:, :, 3].astype(int)).max(), 18)
        self.assertEqual(alpha[0, 0], 0)
        self.assertEqual(alpha[-1, -1], 255)
        self.assertGreaterEqual(len(np.unique(alpha)), 8)
        self.assertGreater(data[128], data[129])

    def test_bc1_binary_transparency(self):
        pixels = np.full((4, 4, 4), [255, 0, 0, 255], dtype=np.uint8)
        pixels[:2, :, 3] = 0
        _, data = self.write(pixels, compression="DXT1", mipmaps=False)
        decoded = self.decode(data)
        np.testing.assert_array_equal(decoded[:, :, 3], pixels[:, :, 3])
        np.testing.assert_array_equal(decoded[2:, :, :3], pixels[2:, :, :3])
        c0, c1 = struct.unpack_from("<HH", data, 128)
        self.assertLessEqual(c0, c1)

    def test_header_length_and_full_mip_chain_for_all_shapes(self):
        for compression, block_bytes in (("DXT1", 8), ("DXT5", 16)):
            for width, height in ((1, 1), (4, 4), (7, 5), (1, 9), (16, 8), (13, 1)):
                for mipmaps in (False, True):
                    with self.subTest(compression=compression, size=(width, height), mipmaps=mipmaps):
                        pixels = np.full((height, width, 4), 255, dtype=np.uint8)
                        info, data = self.write(pixels, compression=compression, mipmaps=mipmaps)
                        dimensions = [(width, height)]
                        if mipmaps:
                            while dimensions[-1] != (1, 1):
                                w, h = dimensions[-1]
                                dimensions.append((max(1, w // 2), max(1, h // 2)))
                        sizes = [((w + 3) // 4) * ((h + 3) // 4) * block_bytes for w, h in dimensions]
                        self.assertEqual(data[:4], b"DDS ")
                        self.assertEqual(struct.unpack_from("<I", data, 4)[0], 124)
                        self.assertEqual(data[84:88], compression.encode("ascii"))
                        self.assertEqual(info["header_size"], 128)
                        self.assertEqual(info["mip_count"], len(dimensions))
                        self.assertEqual(info["linear_size"], sizes[0])
                        self.assertEqual([x["size"] for x in info["levels"]], sizes)
                        self.assertEqual([(x["width"], x["height"]) for x in info["levels"]], dimensions)
                        self.assertEqual(len(data), 128 + sum(sizes))
                        self.assertEqual(info["byte_length"], len(data))
                        self.assertEqual(info["flags"], 0x81007 | (0x20000 if len(sizes) > 1 else 0))
                        self.assertEqual(info["caps"], 0x1000 | (0x400008 if len(sizes) > 1 else 0))
                        self.assertEqual(struct.unpack_from("<I", data, 76)[0], 32)
                        self.assertEqual(struct.unpack_from("<I", data, 80)[0], 4)
                        offset = 128
                        for level, expected in zip(info["levels"], sizes):
                            self.assertEqual(level["offset"], offset)
                            offset += expected
                        self.assertEqual(offset, len(data))
                        self.assertEqual(self.decode(data).shape, pixels.shape)
                        self.assertEqual(inspect_dds(memoryview(data))["levels"], info["levels"])
                        self.assertEqual(inspect_dds(self.path)["levels"], info["levels"])

    def test_repeat_edge_padding_matches_explicit_padding(self):
        rng = np.random.default_rng(127)
        source = rng.integers(0, 256, (5, 7, 4), dtype=np.uint8)
        padded = np.pad(source, ((0, 3), (0, 1), (0, 0)), mode="edge")
        for compression in ("DXT1", "DXT5"):
            _, small = self.write(source, compression=compression, mipmaps=False)
            _, large = self.write(padded, compression=compression, mipmaps=False)
            self.assertEqual(small[128:], large[128:])
        # A 1x1 image is still exactly one complete block of repeated texels.
        source = source[:1, :1]
        _, tiny = self.write(source, mipmaps=False)
        _, full = self.write(np.tile(source, (4, 4, 1)), mipmaps=False)
        self.assertEqual(tiny[128:], full[128:])
        self.assertEqual(len(tiny), 144)

    def test_data_channels_are_not_alpha_premultiplied(self):
        pixels = np.zeros((2, 2, 4), dtype=np.uint8)
        pixels[:, 0] = [255, 255, 255, 0]
        pixels[:, 1] = [0, 0, 0, 255]
        _, data = self.write(pixels, semantic="data")
        last = self.decode_level(data, 1)[0, 0]
        np.testing.assert_allclose(last[:3], 128, atol=5)
        self.assertEqual(last[3], 128)

    def test_linear_srgb_color_mips(self):
        pixels = np.full((2, 2, 4), 255, dtype=np.uint8)
        pixels[:, 0, :3] = 0
        pixels[:, :, 3] = 117
        _, data = self.write(pixels, semantic="data")
        ordinary = self.decode_level(data, 1)[0, 0]
        _, data = self.write(pixels, semantic="color")
        linear = self.decode_level(data, 1)[0, 0]
        np.testing.assert_allclose(ordinary[:3], 128, atol=5)
        np.testing.assert_allclose(linear[:3], 188, atol=5)
        self.assertEqual(linear[3], 117)

    def test_normal99a_reconstructs_and_renormalizes_vectors(self):
        pixels = np.empty((2, 2, 4), dtype=np.uint8)
        pixels[:, 0] = [40, 128, 60, 255]  # approximately +X
        pixels[:, 1] = [200, 0, 180, 128]  # approximately -Y (native G=Y)
        _, data = self.write(pixels, semantic="normal99a")
        normal = self.decode_level(data, 1)[0, 0].astype(float)
        self.assertAlmostEqual(normal[3], 218, delta=3)
        self.assertAlmostEqual(normal[1], 37, delta=3)
        self.assertAlmostEqual(normal[0], 120, delta=5)
        self.assertAlmostEqual(normal[2], 120, delta=5)
        x, y = normal[3] / 127.5 - 1, normal[1] / 127.5 - 1
        self.assertAlmostEqual(x * x + y * y, 1, delta=0.08)

    def test_noncontiguous_arrays_aliases_and_no_source_mutation(self):
        source = np.arange(6 * 10 * 4, dtype=np.uint8).reshape(6, 10, 4)
        original = source.copy()
        for alias, expected in (("bc1", "DXT1"), ("BC3", "DXT5")):
            info, data = self.write(source[::-1, ::2], compression=alias)
            self.assertEqual(info["compression"], expected)
            self.assertEqual(self.decode(data).shape, (6, 5, 4))
        np.testing.assert_array_equal(source, original)

    def test_batch_boundaries_decode(self):
        # More than 4096 blocks crosses the encoder's bounded batch boundary.
        pixels = np.full((260, 260, 4), [12, 100, 231, 77], dtype=np.uint8)
        info, data = self.write(pixels)
        self.assertEqual(info["mip_count"], 9)
        decoded = self.decode(data)
        np.testing.assert_array_equal(decoded[:, :, 3], 77)
        np.testing.assert_allclose(decoded[:, :, :3], np.broadcast_to([12, 100, 231], decoded[:, :, :3].shape), atol=5)

    def test_invalid_write_inputs(self):
        good = np.zeros((4, 4, 4), dtype=np.uint8)
        for value in (np.zeros((0, 4, 4), dtype=np.uint8),
                      np.zeros((4, 4, 3), dtype=np.uint8),
                      np.zeros((4, 4, 4), dtype=np.float32),
                      np.zeros((4, 4), dtype=np.uint8)):
            with self.subTest(shape=value.shape), self.assertRaises(ValueError):
                self.write(value)
        with self.assertRaises(TypeError):
            self.write([[[0, 0, 0, 0]]])
        for kwargs in ({"compression": "DXT3"}, {"compression": None},
                       {"semantic": "rgb"}, {"semantic": []}, {"mipmaps": 1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.write(good, **kwargs)

    def test_invalid_headers_and_payloads(self):
        _, valid = self.write(Image.new("RGBA", (7, 5)))
        for bad in (b"", b"DDS ", valid[:127], b"BAD " + valid[4:],
                    valid[:-1], valid + b"extra"):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                inspect_dds(bad)
        for offset, value in ((4, 123), (8, 0), (8, 0x8100F), (12, 0),
                              (16, 0), (20, 1), (24, 2), (28, 99),
                              (76, 31), (80, 0), (84, 0),
                              (108, 0), (108, 0x1000), (112, 0x200)):
            broken = bytearray(valid)
            struct.pack_into("<I", broken, offset, value)
            with self.subTest(offset=offset, value=value), self.assertRaises(ValueError):
                inspect_dds(broken)
        with self.assertRaises(FileNotFoundError):
            inspect_dds(Path(self.directory.name) / "absent.dds")


if __name__ == "__main__":
    unittest.main()
