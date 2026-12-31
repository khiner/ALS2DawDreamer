"""Instrument profile, portable sample binding and audible voice regression tests."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from xml.etree import ElementTree as ET

import numpy as np
import soundfile as sf

from als2dawdreamer.convert import convert, parse
from als2dawdreamer.instruments import parse_instrument
from tests import FIXTURES
from tests.audio_compare import live_reference, rms
from tests.measure_operator_release import measure, measure_audio
from tests.test_conversion import read_live_set, write_live_set
from tests.test_render import ROOT, render_audio, render_cli

TAGS = {"Operator": "Operator", "Drift": "Drift", "Simpler": "OriginalSimpler", "Drum Sampler": "DrumCell"}


def fixture(name, folder="devices"):
    path = FIXTURES / folder / (name + ".als")
    return read_live_set(path).find(".//MidiTrack/DeviceChain/DeviceChain/Devices/" + TAGS[name]), path


class InstrumentTests(unittest.TestCase):
    def test_saved_profiles_and_neighboring_rejections(self):
        for name in TAGS:
            with self.subTest(name=name):
                xml, path = fixture(name)
                device = parse_instrument(xml, path, 120)
                if "sample" in device:
                    self.assertTrue(Path(device["sample"]).is_absolute())
                xml, path = fixture(name, "negative")
                with self.assertRaises(ValueError):
                    parse_instrument(xml, path, 120)
        self.assertIsNone(parse_instrument(ET.Element("Unknown"), ROOT, 120))

    def test_drum_gate_and_pan_on_a_short_note(self):
        rate = 48000
        song = parse(FIXTURES / "devices/Drum Sampler.als")
        track, = song["tracks"]
        song["end"] = .8
        track["notes"] = [(60, 100, 0, .1)]
        controls = track["instrument"]["controls"]
        controls["decay"] = .02
        trigger = render_audio(song, rate, tail=0)
        controls.update(drumGate=1, drumPan=-1)
        gated = render_audio(song, rate, tail=0)
        self.assertGreater(np.max(np.abs(gated[:rate // 20, 0])), .01)
        self.assertLess(np.max(np.abs(gated[:, 1])), 1e-7)
        after_note_off = slice(rate // 10, rate // 5)
        self.assertGreater(np.max(np.abs(trigger[after_note_off])), .001)
        self.assertLess(np.max(np.abs(gated[after_note_off])), 1e-7)

    def test_relocated_sample_projects_keep_pitch_levels_and_velocity(self):
        for name in ("Simpler", "Drum Sampler"):
            xml, path = fixture(name)
            device = parse_instrument(xml, path, 120)
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                tree = read_live_set(path)
                dev = tree.find(".//MidiTrack/DeviceChain/DeviceChain/Devices/" + TAGS[name])
                ref = dev.find(".//SampleRef/FileRef")
                asset = folder / "original.wav"
                shutil.copy(device["sample"], asset)
                ref.find("Path").set("Value", str(asset))
                ref.find("RelativePath").set("Value", asset.name)
                source = folder / "source.als"
                write_live_set(tree, source)
                original = folder / "project"
                convert(source, original)
                relocated = folder / "moved project"
                original.rename(relocated)
                asset.unlink()
                source.unlink()
                song = json.loads((relocated / "arrangement.json").read_text())
                self.assertFalse(Path(song["tracks"][0]["instrument"]["sample"]).is_absolute())
                for rate in (44100, 48000):
                    output = folder / "mix.wav"
                    render_cli(relocated, output, rate)
                    actual = sf.read(output)[0][rate // 2 : rate // 2 + 2 * rate]
                    self.assertEqual(actual.shape, (2 * rate, 2))
                    first, second = np.split(actual, 2)
                    if name == "Simpler":
                        levels, hz = (.01625, .01454), 440
                    else:
                        levels = (.01562, .01467) if rate == 44100 else (.01442, .01354)
                        hz = 122 if rate == 44100 else 121
                    np.testing.assert_allclose(rms(first), levels, rtol=.005)
                    self.assertEqual(np.argmax(abs(np.fft.rfft(first[:, 0] * np.hanning(rate)))), hz)
                    # The two hits differ in velocity but start at the same sample.
                    np.testing.assert_allclose(second, first * .52481, atol=2e-6)

    def test_operator_occupied_release_voices_in_live_fixture(self):
        path = FIXTURES / "instrument_probes/Operator Release Voices.als"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / "release"
            convert(path, project)
            for rate in (44100, 48000):
                with self.subTest(rate=rate):
                    output = root / "release.wav"
                    render_cli(project, output, rate)
                    actual = measure(rate, output)
                    early = np.array(actual["release_with_seventh"])
                    control = np.array(actual["release_without_seventh"])
                    self.assertLess(early[0] / control[0], 0.1)
                    # All six voices are occupied. Only the first is stolen by the early seventh.
                    held = .04972
                    np.testing.assert_allclose(actual["held"], [held] * 6 + [0], atol=2e-6, rtol=.012)
                    np.testing.assert_allclose(control, [.002573, .002585, .002433, .002421,
                                                         .002420, .002421, 0], atol=2e-6, rtol=.012)
                    np.testing.assert_allclose(early, [.000220, .002440, *control[2:6], held],
                                               atol=2e-6, rtol=.012)
                    np.testing.assert_allclose(actual["before_late_seventh"], 0, atol=2e-6)
                    np.testing.assert_allclose(actual["late_seventh"], [0] * 6 + [held], atol=2e-6, rtol=.012)
                    live = live_reference(path.stem, rate)
                    if live is not None:
                        for window, levels in measure_audio(live, rate).items():
                            np.testing.assert_allclose(actual[window], levels, atol=2e-6, rtol=.012)
