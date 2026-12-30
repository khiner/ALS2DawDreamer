import hashlib
import json
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from ableton2dawdreamer.convert import parse
from ableton2dawdreamer.portable import encode_assets, export, resolve_assets
from tests import FIXTURES
from tests.live_set_xml import read, save, set_value


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root = self.scratch / "source"
        self.root.mkdir()
        self.sample = self.root / "samples" / "Glass α.wav"
        self.sample.parent.mkdir()
        self.sample.write_bytes(b"sample data")
        self.song = {"tracks": [{"audio_clips": [{"sample": str(self.sample)}]}]}

    def test_all_file_fields_survive_relocation_and_shared_bindings(self):
        sfz = self.root / "maps" / "kit.sfz"
        sfz.parent.mkdir()
        dependency = "../samples/Glass α.wav"
        sfz.write_text(f"<region> sample={dependency}", encoding="utf-8")
        tuning = self.root / "tuning.scl"
        tuning.write_bytes(b"tuning data")
        self.song["tracks"].append({"instrument": {"sample_layers": [
            {"sample": str(self.sample)},
            {"sfz": str(sfz), "tuning_file": str(tuning),
             "sfz_dependencies": {dependency: str(self.sample)}},
        ]}})
        encoded, manifest = encode_assets(self.song, self.root)
        clip = encoded["tracks"][0]["audio_clips"][0]
        layers = encoded["tracks"][1]["instrument"]["sample_layers"]
        self.assertEqual(clip["sample"], layers[0]["sample"])
        self.assertEqual(clip["sample"], layers[1]["sfz_dependencies"][dependency])
        self.assertEqual({
            record["path"]: record["sha256"] for record in manifest["files"].values()
        }, {file.relative_to(self.root).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
            for file in (self.sample, sfz, tuning)})
        self.assertEqual(self.song, resolve_assets(encoded, manifest, self.root))
        relocated = self.scratch / "new location"
        shutil.move(self.root, relocated)
        replay = resolve_assets(encoded, manifest, relocated)
        layers = replay["tracks"][1]["instrument"]["sample_layers"]
        self.assertEqual(Path(layers[0]["sample"]), relocated / self.sample.relative_to(self.root))
        self.assertEqual(Path(layers[1]["sfz"]), relocated / sfz.relative_to(self.root))
        self.assertEqual(Path(layers[1]["tuning_file"]), relocated / tuning.name)
        self.assertEqual(layers[0]["sample"], layers[1]["sfz_dependencies"][dependency])
        self.assertIsInstance(clip["sample"], dict)

    def test_manifest_rejects_unbound_wrong_or_missing_files(self):
        encoded, manifest = encode_assets(self.song, self.root)
        asset_id = encoded["tracks"][0]["audio_clips"][0]["sample"]["asset"]
        with self.assertRaisesRegex(ValueError, "missing asset binding"):
            resolve_assets(encoded, {"version": 1, "files": {}}, self.root)
        for version in (True, 2, "1"):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "version 1"):
                resolve_assets(encoded, dict(manifest, version=version), self.root)
        with self.assertRaisesRegex(ValueError, "expected an asset reference in sample"):
            resolve_assets(self.song, manifest, self.root)
        self.sample.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            resolve_assets(encoded, manifest, self.root)
        manifest["files"][asset_id]["sha256"] = "not a hash"
        with self.assertRaisesRegex(ValueError, "lowercase SHA-256"):
            resolve_assets(encoded, manifest, self.root)
        manifest["files"][asset_id]["sha256"] = "0" * 64
        self.sample.unlink()
        with self.assertRaisesRegex(ValueError, "cannot resolve"):
            resolve_assets(encoded, manifest, self.root)

    def test_path_validation_and_symlink_escape(self):
        encoded, manifest = encode_assets(self.song, self.root)
        binding = next(iter(manifest["files"].values()))
        for path in ("/etc/passwd", "../escape.wav", "samples/../../escape.wav", "samples/./Glass.wav",
                     "C:/escape.wav", "samples\\Glass.wav", "samples//Glass.wav", ""):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "root-relative POSIX"):
                binding["path"] = path
                resolve_assets(encoded, manifest, self.root)
        binding["path"] = "samples"
        with self.assertRaisesRegex(ValueError, "not a regular file"):
            resolve_assets(encoded, manifest, self.root)
        source = self.scratch / self.sample.name
        shutil.move(self.sample, source)
        self.sample.symlink_to(source)
        binding["path"] = self.sample.relative_to(self.root).as_posix()
        with self.assertRaisesRegex(ValueError, "escapes asset root"):
            resolve_assets(encoded, manifest, self.root)
        with self.assertRaisesRegex(ValueError, "escapes asset root"):
            encode_assets(self.song, self.root)

    def test_sfz_dependency_needs_verified_binding_even_if_preset_matches(self):
        self.song["tracks"][0]["instrument"] = {
            "sfz": str(self.sample), "sfz_dependencies": {"dep.wav": str(self.root / "dep.wav")},
        }
        (self.root / "dep.wav").write_bytes(b"dependent payload")
        encoded, manifest = encode_assets(self.song, self.root)
        (self.root / "dep.wav").write_bytes(b"modified dependent payload")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch.*dep.wav"):
            resolve_assets(encoded, manifest, self.root)

    def test_export_uses_raw_live_paths_only_at_sample_lookup(self):
        tree = read(FIXTURES / "devices/Simpler.als")
        ref = tree.find(".//OriginalSimpler//SampleRef/FileRef")
        absolute, relative = "/old/Glass α.wav", "./original.wav"
        set_value(ref, "Path", absolute)
        set_value(ref, "RelativePath", relative)
        ET.SubElement(tree, "FileRef")  # Unused references must not trigger a lookup.
        source = self.scratch / "song.als"
        save(tree, source)
        shutil.copyfile(FIXTURES.parents[1] / "examples/Samples/Glass.wav", self.sample)
        (self.scratch / relative).write_bytes(b"not audio")
        calls = []

        def lookup(*, kind, path, relative_path):
            calls.append((kind, path, relative_path))
            return self.sample.relative_to(self.root)

        stat = Path.stat

        def guard(file, *args, **kwargs):
            self.assertNotIn(file, (Path(absolute), self.scratch / relative))
            return stat(file, *args, **kwargs)

        output = self.scratch / "portable"
        with patch.object(Path, "stat", guard):
            export(source, output, asset_root=self.root, resolve_asset=lookup)
        self.assertEqual(calls, [("sample", absolute, relative)])
        song = json.loads((output / "arrangement.json").read_text())
        manifest = json.loads((output / "assets.json").read_text())
        instrument = resolve_assets(song, manifest, self.root)["tracks"][0]["instrument"]
        self.assertEqual(instrument["sample"], str(self.sample))
        self.assertEqual(instrument["end"], 13576)
        with self.assertRaisesRegex(ValueError, "unreadable sample"):
            export(source, self.scratch / "local", asset_root=self.root)

        ref.remove(ref.find("RelativePath"))
        save(tree, source)
        parse(source, asset_root=self.root, resolve_asset=lookup)
        self.assertEqual(calls[-1], ("sample", absolute, None))
        outside = self.scratch / "outside.asd"
        outside.touch()
        self.sample.with_suffix(".wav.asd").symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "escapes asset root"):
            parse(source, asset_root=self.root, resolve_asset=lookup)

    def test_audio_clips_and_rack_samples_match_local_lookup(self):
        root = FIXTURES.parents[1]
        for name, saved, target in (
            ("sets/Arrangement Audio MIDI Holdout.als", "Arrangement Audio Assets/Trigger Holdout.wav",
             "tests/fixtures/sets/Arrangement Audio Assets/Trigger Holdout.wav"),
            ("devices/Nested Racks.als", "../../../examples/Samples/Knock.wav", "examples/Samples/Knock.wav"),
        ):
            source = FIXTURES / name
            calls = []

            def lookup(*, kind, path, relative_path):
                calls.append((kind, path, relative_path))
                return Path(target)

            with self.subTest(name=name):
                self.assertEqual(parse(source, asset_root=root, resolve_asset=lookup), parse(source))
                self.assertEqual(calls, [("sample", "", saved)] * 2)

    def test_invalid_callback_results_never_fall_back_to_a_valid_local_file(self):
        source = FIXTURES / "devices/Drum Sampler.als"
        output = self.scratch / "invalid"
        with self.assertRaisesRegex(ValueError, "asset_root"):
            export(source, output, resolve_asset=lambda **kw: Path("kick.wav"))
        outside = self.scratch / "outside.wav"
        outside.write_bytes(b"not audio")
        (self.root / "link").symlink_to(self.scratch, target_is_directory=True)
        for result, error in ((self.sample, "root-relative"), (Path("a/../samples/Glass α.wav"), "root-relative"),
                              (Path("../outside.wav"), "root-relative"), (Path("link/outside.wav"), "escapes"),
                              (Path("missing.wav"), "cannot resolve"), (Path("samples"), "not a regular file"),
                              (None, "root-relative")):
            with self.subTest(result=result), self.assertRaisesRegex(ValueError, error):
                export(source, output, asset_root=self.root, resolve_asset=lambda **kw: result)
            self.assertFalse(output.exists())

    def test_simpler_snap_uses_the_waveform_only_without_saved_markers(self):
        tree = read(FIXTURES / "devices/Simpler.als")
        ref = tree.find(".//OriginalSimpler//SampleRef/FileRef")
        set_value(ref, "RelativePath", self.sample.name)
        local = self.sample.parent / "song.als"
        save(tree, local)
        shutil.copyfile(FIXTURES.parents[1] / "examples/Samples/Glass.wav", self.sample)

        def endpoint(output):
            export(local, output)
            bindings = json.loads((output / "assets.json").read_text())
            self.assertEqual([entry["path"] for entry in bindings["files"].values()], [self.sample.name])
            song = json.loads((output / "arrangement.json").read_text())
            return song["tracks"][0]["instrument"]["end"]

        # Glass.wav's original Live analysis puts the last interior marker at 13576.
        self.assertEqual(endpoint(self.scratch / "estimated"), 13576)
        sidecar = self.sample.with_suffix(".wav.asd")
        sidecar.write_bytes(struct.pack("<2s5I", b"\x06I", 4, 0, 2000, 12000, 14400))
        self.assertEqual(endpoint(self.scratch / "saved"), 12000)

    def test_export_contains_only_json_and_persists_render_geometry(self):
        source = FIXTURES / "sets" / "Arrangement Audio MIDI Holdout.als"
        output = self.scratch / "portable"
        export(source, output, rate=44100, tail=0, frames=100)
        self.assertEqual({file.name for file in output.iterdir()}, {"arrangement.json", "assets.json"})
        arrangement = json.loads((output / "arrangement.json").read_text(encoding="utf-8"))
        manifest = json.loads((output / "assets.json").read_text(encoding="utf-8"))
        self.assertEqual(arrangement["render"], {"rate": 44100, "tail": 0, "frames": 100})
        self.assertEqual(set(manifest), {"version", "files"})
        self.assertTrue(manifest["files"])
        self.assertEqual({file.parent.name for file in (
            Path(clip["sample"]) for track in resolve_assets(arrangement, manifest, source.parent)["tracks"]
            for clip in track.get("audio_clips", ())
        )}, {"Arrangement Audio Assets"})
        with self.assertRaises(FileExistsError):
            export(source, output)
        with self.assertRaisesRegex(ValueError, "escapes asset root"):
            export(source, self.scratch / "too narrow", asset_root=self.root)
        self.assertFalse((self.scratch / "too narrow").exists())
        with self.assertRaisesRegex(ValueError, "positive integer"):
            export(source, self.scratch / "bad geometry", frames=0)
        self.assertFalse((self.scratch / "bad geometry").exists())
        for options in ({"start_beat": 4}, {"frames": 100}, {"tail": 1}):
            with self.assertRaisesRegex(ValueError, "end.beat"):
                export(source, self.scratch / "invalid range", end_beat=4, **options)
        excerpt = self.scratch / "excerpt"
        export(source, excerpt, start_beat=.5, end_beat=4)
        settings = json.loads((excerpt / "arrangement.json").read_text(encoding="utf-8"))["render"]
        self.assertEqual(settings, {"start_beat": .5, "end_beat": 4})
