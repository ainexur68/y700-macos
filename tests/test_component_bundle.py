import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "port/tb321fu/tools/component_bundle.py"
SPEC = importlib.util.spec_from_file_location("component_bundle", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class ComponentBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.manifest = self.root / "bundle/manifest.json"
        self.source = self.root / "source.bin"
        self.source.write_bytes(b"UEFI component v1\n")

    def tearDown(self):
        self.temp.cleanup()

    def add(self, source=None, name="uefi"):
        args = type("Args", (), {
            "file": source or self.source, "manifest": self.manifest, "name": name,
            "board": "tb321fu", "profile": "macos-27.3-26C5035r", "version": "test-v1",
            "source_commit": "a" * 40, "artifact_type": "test", "cache_dir": None})()
        MODULE.add_component(args)

    def test_add_verify_and_materialize(self):
        self.add()
        args = type("Args", (), {"manifest": self.manifest, "cache_dir": None, "names": None})()
        manifest = MODULE.verify_manifest(args)
        self.assertEqual(manifest["components"]["uefi"]["sha256"], MODULE.sha256_file(self.source))
        output = self.root / "stage"
        stage_args = type("Args", (), {"manifest": self.manifest, "cache_dir": None,
            "names": None, "output": output, "force": False})()
        MODULE.materialize(stage_args)
        self.assertEqual((output / "uefi/source.bin").read_bytes(), self.source.read_bytes())
        self.assertTrue((output / "component-manifest.json").is_file())

    def test_detects_corruption(self):
        self.add()
        manifest = json.loads(self.manifest.read_text())
        cached = self.manifest.parent / manifest["cache_dir"] / manifest["components"]["uefi"]["cache_path"]
        cached.write_bytes(b"tampered")
        args = type("Args", (), {"manifest": self.manifest, "cache_dir": None, "names": None})()
        with self.assertRaises(SystemExit): MODULE.verify_manifest(args)

    def test_replacing_component_keeps_old_content_addressed_object(self):
        self.add()
        first = json.loads(self.manifest.read_text())["components"]["uefi"]["cache_path"]
        second = self.root / "source-v2.bin"
        second.write_bytes(b"UEFI component v2\n")
        self.add(second)
        manifest = json.loads(self.manifest.read_text())
        self.assertNotEqual(first, manifest["components"]["uefi"]["cache_path"])
        self.assertTrue((self.manifest.parent / "cache" / first).is_file())

    def test_rejects_board_mismatch(self):
        self.add()
        args = type("Args", (), {"file": self.source, "manifest": self.manifest, "name": "kernel",
            "board": "other-board", "profile": "macos-27.3-26C5035r", "version": "test",
            "source_commit": None, "artifact_type": None, "cache_dir": None})()
        with self.assertRaises(SystemExit): MODULE.add_component(args)

    def test_resolve_components_verifies_required_set(self):
        for name, artifact_type in (
            ("uefi", "fastboot-boot-v4-uefi-only"),
            ("vendor-boot", "packed-vendor-boot-b-v4"),
            ("vendor-report", "vendor-boot-report"),
            ("kernel", "prelinked"),
            ("kernel-report", "prelink-report"),
            ("adt", "apple-device-tree"),
            ("data-seed", "DBRDISK1"),
        ):
            source = self.root / f"{name}.bin"
            source.write_bytes((name + "\\n").encode())
            args = type("Args", (), {
                "file": source, "manifest": self.manifest, "name": name,
                "board": "tb321fu", "profile": "macos-27.3-26C5035r",
                "version": "test-v1", "source_commit": "b" * 40,
                "artifact_type": artifact_type, "cache_dir": None})()
            MODULE.add_component(args)
        resolved = MODULE.resolve_components(
            self.manifest,
            ("uefi", "vendor-boot", "vendor-report", "kernel", "kernel-report", "adt", "data-seed"),
            expected_board="tb321fu",
            expected_profile="macos-27.3-26C5035r",
            required_artifact_types={"kernel": "prelinked", "kernel-report": "prelink-report"},
        )
        self.assertEqual(set(resolved["components"]), {
            "uefi", "vendor-boot", "vendor-report", "kernel", "kernel-report", "adt", "data-seed"})
        self.assertEqual(resolved["components"]["kernel"]["metadata"]["artifact_type"], "prelinked")
        self.assertEqual(resolved["components"]["kernel"]["path"].read_bytes(), b"kernel\\n")

    def test_resolve_components_rejects_wrong_profile(self):
        self.add()
        with self.assertRaises(SystemExit):
            MODULE.resolve_components(self.manifest, ("uefi",), expected_profile="other-profile")

    def test_resolve_components_rejects_wrong_artifact_type(self):
        self.add()
        with self.assertRaises(SystemExit):
            MODULE.resolve_components(
                self.manifest, ("uefi",), required_artifact_types={"uefi": "fastboot-boot-v4-uefi-only"})

    def test_resolve_components_rejects_missing_component(self):
        self.add()
        with self.assertRaises(SystemExit):
            MODULE.resolve_components(self.manifest, ("kernel",))

    def test_rejects_unsafe_cache_path(self):
        self.add()
        manifest = json.loads(self.manifest.read_text())
        manifest["components"]["uefi"]["cache_path"] = "../../outside"
        self.manifest.write_text(json.dumps(manifest))
        args = type("Args", (), {"manifest": self.manifest, "cache_dir": None, "names": None})()
        with self.assertRaises(SystemExit): MODULE.verify_manifest(args)

    def test_rejects_cache_directory_escape(self):
        self.add()
        manifest = json.loads(self.manifest.read_text())
        manifest["cache_dir"] = "../../outside"
        self.manifest.write_text(json.dumps(manifest))
        args = type("Args", (), {"manifest": self.manifest, "cache_dir": None, "names": None})()
        with self.assertRaises(SystemExit): MODULE.verify_manifest(args)

if __name__ == "__main__":
    unittest.main()
