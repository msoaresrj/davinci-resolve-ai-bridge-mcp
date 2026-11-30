import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge import client, policy, transport  # noqa: E402


class PathAllowlistTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "TINY_Music_Factory"
        (self.root / "Proj" / "02_Visual").mkdir(parents=True)
        self.outside = self.base / "outside"
        self.outside.mkdir()
        self.env = {policy.ENV: str(self.root)}

    def check(self, operation, params, env=None):
        policy.check(operation, params, self.env if env is None else env)

    def test_unset_keeps_original_behavior(self):
        self.check("import_media", {"paths": [str(self.outside / "x.mp4")]}, env={})

    def test_paths_inside_root_are_accepted(self):
        inside = self.root / "Proj" / "02_Visual" / "scene.mp4"
        self.check("import_media", {"paths": [str(inside)]})
        self.check("append_media", {"paths": [str(inside)], "media_ids": []})
        self.check("add_image", {"path": str(inside)})
        self.check("render_current_timeline", {"output_dir": str(self.root / "Proj" / "05_Render")})
        self.check("render_current_timeline", {"output_dir": str(self.root)})

    def test_every_path_parameter_is_enforced(self):
        bad = str(self.outside / "x.mp4")
        for operation, params in (("import_media", {"paths": [str(self.root / "ok.mp4"), bad]}),
                                  ("append_media", {"paths": [bad]}),
                                  ("add_image", {"path": bad}),
                                  ("render_current_timeline", {"output_dir": str(self.outside)})):
            with self.subTest(operation=operation), self.assertRaises(policy.PathNotAllowed):
                self.check(operation, params)

    def test_traversal_and_sibling_prefix_are_refused(self):
        for value in (self.root / ".." / "outside" / "x.mp4",
                      self.base / "TINY_Music_Factory_evil" / "x.mp4"):
            with self.subTest(value=value), self.assertRaises(policy.PathNotAllowed):
                self.check("add_image", {"path": str(value)})

    @unittest.skipIf(os.name == "nt", "symlink creation needs privileges on Windows")
    def test_symlink_escape_is_refused(self):
        link = self.root / "link"
        link.symlink_to(self.outside, target_is_directory=True)
        with self.assertRaises(policy.PathNotAllowed):
            self.check("add_image", {"path": str(link / "x.png")})

    def test_multiple_roots(self):
        env = {policy.ENV: os.pathsep.join([str(self.root), str(self.outside)])}
        self.check("add_image", {"path": str(self.outside / "x.png")}, env=env)

    def test_operations_without_paths_and_empty_values_pass(self):
        self.check("timeline_overview", {"path": "/anything"})
        self.check("append_media", {"paths": [], "media_ids": ["abc"]})

    def test_transport_refuses_before_any_dispatch(self):
        with patch.dict(os.environ, self.env), \
                patch.object(transport.lua_transport, "probe", side_effect=AssertionError("dispatched")), \
                patch.object(transport, "direct_operations", side_effect=AssertionError("dispatched")):
            with self.assertRaises(client.BridgeCallError) as caught:
                transport.call("add_image", {"path": str(self.outside / "x.png")})
        self.assertIn("Nothing was sent", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
