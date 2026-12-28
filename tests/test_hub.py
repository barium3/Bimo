"""Hub policy tests. Use tiny synthetic pack files and never contact a server."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock

from bimo import Bimo, ResourceError, hub
from bimo.cli import main
from bimo.resources import digest, FILES, REQUIRES, FAMILY


class Miss(FileNotFoundError):
    pass


class HubTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"BIMO_HOME": "", "BIMO_OFFLINE": "",
                                                  "HF_HUB_OFFLINE": "", "BIMO_REPO_ID": "test/Bimo"}))
        self.path = Path(self.enterContext(TemporaryDirectory()))
        hashes = {}
        for pack, files in FILES.items():
            folder = self.path / pack
            folder.mkdir()
            for name in files:
                (folder / name).write_text("example")
            manifest = folder / "manifest.json"
            manifest.write_text(json.dumps(dict(schema=1, pack=pack, family=FAMILY,
                files={n:digest(folder/n) for n in files}, requires={k:hashes[k] for k in REQUIRES[pack]})))
            hashes[pack] = digest(manifest)
        index = self.path / "bimo.json"
        index.write_text(json.dumps(dict(schema=1, family=FAMILY, version=hub.MODEL_VERSION, packs=hashes)))
        self.enterContext(patch.object(hub, "RELEASE_SHA256", digest(index)))
        self.conn = Mock(return_value=str(self.path))
        self.enterContext(patch.object(hub, "_client", return_value=(self.conn, Miss)))
        self.writer = self.enterContext(patch.object(Bimo, "_load", side_effect=lambda r, *_:r))

    def test_cold_start(self):
        self.conn.side_effect = [Miss(), str(self.path)]
        self.assertEqual(Bimo.load(cache_dir=self.path).root, self.path.resolve())
        cached, remote = [c.kwargs for c in self.conn.call_args_list]
        self.assertIs(cached["local_files_only"], True)
        self.assertIs(cached["token"], False)
        self.assertFalse(remote.get("local_files_only", False))
        self.assertEqual(remote["revision"], hub.TAG)
        self.assertEqual(set(remote["allow_patterns"]),
                         {p.relative_to(self.path).as_posix() for p in self.path.rglob("*") if p.is_file()})

    def test_warm_and_offline(self):
        for offline in (False, True):
            self.conn.reset_mock()
            r = Bimo.from_pretrained("test/Bimo", local_files_only=offline, token="never-forward-on-hit")
            self.assertEqual(len(r.verify()), 5)
            self.assertEqual(self.conn.call_count, 1)
            self.assertTrue(self.conn.call_args.kwargs["local_files_only"])
            self.assertIs(self.conn.call_args.kwargs["token"], False)

    def test_no_implicit_network(self):
        self.conn.side_effect = Miss()
        for variable in ("BIMO_OFFLINE", "HF_HUB_OFFLINE"):
            with patch.dict(os.environ, {variable:"1"}):
                with self.assertRaises(ResourceError) as ctx:
                    Bimo.load()
                self.assertEqual(ctx.exception.code, "offline")
                with self.assertRaises(ResourceError):
                    hub.download(force_download=True)
        self.assertEqual(self.conn.call_count, 2)
        self.assertTrue(all(c.kwargs["local_files_only"] for c in self.conn.call_args_list))

    def test_local_priority(self):
        with patch.dict(os.environ, {"BIMO_HOME": str(self.path)}):
            self.assertEqual(Bimo.load().root, self.path.resolve())
            self.assertEqual(Bimo.load(self.path/"missing").root, (self.path/"missing").resolve())
            with self.assertRaises(ResourceError):
                Bimo.load("")
            self.conn.assert_not_called()
            Bimo.from_pretrained("test/Bimo")
            self.conn.assert_called_once()

    def test_tamper(self):
        for rel in ("style/default.json", "base/manifest.json", "bimo.json"):
            file = self.path / rel
            original = file.read_bytes()
            file.write_text("{}")
            with self.assertRaises(ResourceError):
                Bimo.from_pretrained("test/Bimo")
            self.writer.assert_not_called()
            file.write_bytes(original)

    def test_force_and_partial(self):
        hub.download(force_download=True)
        self.assertTrue(self.conn.call_args.kwargs["force_download"])
        (self.path / "structure/planner.safetensors").unlink()
        with self.assertRaises(ResourceError) as ctx:
            Bimo.load(local_files_only=True)
        self.assertEqual(ctx.exception.code, "incomplete_snapshot")
        self.writer.assert_not_called()

    def test_version_alias_and_incompatible_descriptor(self):
        from bimo import __version__
        self.assertEqual(hub.TAG, "v" + __version__)
        self.assertEqual(hub.MODEL_VERSION, __version__)
        index = self.path / "bimo.json"
        manifest = json.loads(index.read_text())
        for bad in ("0.1.1", None, 1, "", "0.1.0-other"):
            index.write_text(json.dumps(dict(manifest, version=bad)))
            with patch.object(hub, "RELEASE_SHA256", digest(index)):
                with self.assertRaises(ResourceError) as ctx:
                    hub.verify_snapshot(self.path)
                self.assertEqual(ctx.exception.code, "version_mismatch")

    def test_invalid_revision(self):
        for version in ("main", "v0.0.9", "../../unexpected"):
            with self.assertRaises(ResourceError) as ctx:
                Bimo.from_pretrained("test/Bimo", revision=version)
            self.assertEqual(ctx.exception.code, "version_mismatch")
        self.conn.assert_not_called()

    def test_official_commit_and_tag(self):
        self.assertRegex(hub.REVISION, r"^[0-9a-f]{40}$")
        for requested in (None, hub.TAG, hub.REVISION):
            Bimo.from_pretrained(hub.DEFAULT_REPO, revision=requested)
            self.assertEqual(self.conn.call_args.kwargs["revision"], hub.REVISION)
        with self.assertRaises(ResourceError):
            Bimo.from_pretrained(hub.DEFAULT_REPO, revision="0"*40)
        self.assertEqual(self.conn.call_count, 3)

    def test_errors_redact_request(self):
        self.conn.side_effect = [Miss(), RuntimeError("private-url")]
        with self.assertRaises(ResourceError) as ctx:
            Bimo.load()
        self.assertNotIn("private-url", str(ctx.exception))
        self.assertEqual(ctx.exception.code, "download_failed")

    def test_cli(self):
        with redirect_stdout(StringIO()) as out:
            main(["--offline", "download", "--repo-id", "test/Bimo"])
        self.assertEqual(Path(out.getvalue().strip()), self.path.resolve())
        self.assertTrue(self.conn.call_args.kwargs["local_files_only"])
