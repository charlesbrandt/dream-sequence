"""capture.py holding bone lengths, on a synthetic GLB: no GPU, Blender or footage."""
import json, math, struct, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/dream-sequence/scripts/motion-capture"))
import capture  # noqa: E402

# root -> hips -> upper -> fore -> {hand (zero length), helper}; "prop" is not part of the skin
NODES = [{"children": [1]}, {"children": [2]}, {"children": [3]}, {"children": [4, 5]}, {}, {}, {}]
# metres per frame; the forearm collapses on frame 2
TRACKS = {
    1: [(0, 0, 0.9), (0, 0.5, 0.8), (0, 1.0, 1.0), (0, 1.5, 0.9), (0, 2.0, 0.9)],
    3: [(0.26, 0, 0), (0.27, 0, 0), (0, 0.13, 0), (0.25, 0, 0), (0.26, 0, 0)],
    4: [(0, 0, 0)] * 5,
    5: [(0.13, 0, 0), (0.135, 0, 0), (0, 0.065, 0), (0.125, 0, 0), (0.13, 0, 0)],
    6: [(1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0), (5, 0, 0)],
}
ROTATION = [(0, 0, math.sin(a / 2), math.cos(a / 2)) for a in (0, 0.1, 0.2, 0.3, 0.4)]


def glb(path: Path) -> None:
    binary, views, accessors, samplers, channels = b"", [], [], [], []

    def add(rows, kind, node, what):
        nonlocal binary
        raw = b"".join(struct.pack(f"<{len(r)}f", *r) for r in rows)
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(raw)})
        accessors.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(rows), "type": kind})
        binary += raw
        samplers.append({"input": 0, "output": len(accessors) - 1})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": node, "path": what}})

    for node, rows in TRACKS.items():
        add(rows, "VEC3", node, "translation")
    add(ROTATION, "VEC4", 2, "rotation")
    doc = json.dumps({"asset": {"version": "2.0"}, "nodes": NODES, "skins": [{"joints": [0, 1, 2, 3, 4, 5]}],
                      "bufferViews": views, "accessors": accessors,
                      "animations": [{"samplers": samplers, "channels": channels}]}).encode()
    doc += b" " * (-len(doc) % 4)
    body = struct.pack("<I4s", len(doc), b"JSON") + doc + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def read(path: Path) -> dict:
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    out = {}
    for c in doc["animations"][0]["channels"]:
        acc = doc["accessors"][doc["animations"][0]["samplers"][c["sampler"]]["output"]]
        n = {"VEC3": 3, "VEC4": 4}[acc["type"]]
        start = 28 + size + doc["bufferViews"][acc["bufferView"]]["byteOffset"]
        out[c["target"]["node"], c["target"]["path"]] = [
            struct.unpack_from(f"<{n}f", data, start + i * 4 * n) for i in range(acc["count"])]
    return out


class LimbLengths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "clip.glb"
        glb(self.path)
        self.before = read(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def lengths(self, node):
        return [math.hypot(*v) for v in read(self.path)[node, "translation"]]

    def test_lengths_constant_directions_kept(self):
        report = capture.hold_bone_lengths(self.path)
        for node, want in ((3, 0.26), (5, 0.13)):
            for got in self.lengths(node):
                self.assertAlmostEqual(got, want, places=6)
        after = read(self.path)
        for a, b in zip(self.before[3, "translation"], after[3, "translation"]):
            self.assertAlmostEqual(sum(x * y for x, y in zip(a, b)) / math.hypot(*a) / math.hypot(*b), 1, places=6)
        self.assertEqual(report["bones"], 3)
        self.assertAlmostEqual(report["largest_move"], 0.13, places=6)

    def test_rotations_root_motion_and_other_nodes_untouched(self):
        size = self.path.stat().st_size
        capture.hold_bone_lengths(self.path)
        after = read(self.path)
        for key in ((2, "rotation"), (1, "translation"), (6, "translation"), (4, "translation")):
            self.assertEqual(after[key], self.before[key], key)
        self.assertEqual(self.path.stat().st_size, size)

    def test_median_from_frames_the_person_is_seen(self):
        capture.hold_bone_lengths(self.path, [0, 1, 0, 0, 0])
        self.assertAlmostEqual(self.lengths(3)[2], 0.27, places=6)

    def test_unreadable_file_is_left_alone(self):
        self.path.write_bytes(b"not a glb")
        capture.fix_lengths(self.path)
        self.assertEqual(self.path.read_bytes(), b"not a glb")


if __name__ == "__main__":
    unittest.main()
