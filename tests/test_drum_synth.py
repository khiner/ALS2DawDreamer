"""The probe is a synthetic Live Set with the DS Drum Rack's 16 saved pad
settings and nested mappings, one strike per pad, and no Max patch assets.
"""
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import numpy as np
import soundfile as sf

from ableton2dawdreamer.convert import ConversionError, convert, parse
from ableton2dawdreamer.live_xml import value
from ableton2dawdreamer.runtime.macros import prepare
from tests import FIXTURES
from tests.live_set_xml import clip_envelope, envelope, read, save, set_value
from tests.test_render import render_audio, render_cli

SET = FIXTURES / "instrument_probes/Drum Synths.als"
REF = "PatchSlot/Value/MxPatchRef/FileRef/"
PARAMETERS = "ParameterList/ParameterList"


def standalone(pad):
    tree = read(SET)
    track = tree.find(".//MidiTrack")
    device = track.find(f".//DrumBranch[@Id='{pad}']//MxDeviceInstrument")
    for node in device.findall(PARAMETERS + "/*/Timeable"):
        if (mapping := node.find("KeyMidi")) is not None:
            node.remove(mapping)
    track.find("DeviceChain/DeviceChain/Devices")[:] = [device]
    return tree, track, device


def parameter(device, name):
    return next(node for node in device.find(PARAMETERS) if value(node, "Name") == name)


def automate(track, device, name, event, points):
    target = parameter(device, name).find("Timeable")
    node = target.find("AutomationTarget")
    target.remove(node)
    envelope(track, target, ".", node.get("Id"), event, points)


def converted(tree):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "test.als"
        save(tree, path)
        return parse(path)


def isolated(pad, notes=None, **settings):
    song = converted(standalone(pad)[0])
    track = song["tracks"][0]
    track["notes"] = notes if notes is not None else [(60, 100, 0, .01)]
    track["instrument"]["controls"].update(settings)
    song["end"] = max((n[2]+n[3] for n in track["notes"]), default=0)
    return song


class DrumSynthImport(unittest.TestCase):
    def test_nested_stock_devices(self):
        song = parse(SET)
        pads = {c["receive"]: c for c in song["tracks"][0]["instrument"]["chains"]}
        self.assertEqual(set(pads), set(range(36, 52)))
        self.assertEqual({key for key, pad in pads.items() if pad["choke"] == 1}, {42, 44, 46})
        controls = set()
        for pad in pads.values():
            self.assertEqual(pad["play"], 60)
            device = pad["instrument"]["chains"][0]["instrument"]
            self.assertEqual(device["kind"], device["name"].lower().replace(" ", "_"))
            self.assertEqual(len(device["macro_links"]), 1)
            controls.update((device["kind"], key) for key in device["controls"] if key != "active")
        self.assertEqual(len(controls), 55)
        fm = pads[48]["instrument"]
        self.assertAlmostEqual(fm["chains"][0]["instrument"]["controls"]["pitch"], 60, places=4)
        fm["macros"]["1"]["value"] = 127
        edited = prepare(song)
        pad = next(c for c in edited["tracks"][0]["instrument"]["chains"] if c["receive"] == 48)
        self.assertEqual(pad["instrument"]["chains"][0]["instrument"]["controls"]["pitch"], 80)

    def test_grain_slap_layout_and_renaming(self):
        tree, _, device = standalone(36)
        set_value(device, "UserName", "Sub")
        params = device.find(PARAMETERS)
        params.remove(parameter(device, "PhaseReset"))
        for i, node in enumerate(params):
            node.set("Id", str(i))
            set_value(node, "Index", i)
        params[:] = reversed(list(params))
        set_value(parameter(device, "Click"), "Timeable", 1)
        kick = converted(tree)["tracks"][0]["instrument"]
        self.assertEqual((kick["name"], kick["kind"]), ("Sub", "ds_kick"))
        self.assertEqual(kick["controls"]["phaseReset"], 0)
        self.assertEqual(kick["controls"]["click"], 1)
        self.assertAlmostEqual(kick["controls"]["pitch"], 109.160027)

    def test_reject_other_patches_and_bad_controls(self):
        for key, setting, error in ((REF+"OriginalCrc", 0, "patch revision"),
                                    (REF+"RelativePath", "DS Kick.amxd", "unsupported MxDeviceInstrument"),
                                    (REF+"RelativePathType", 1, "unsupported MxDeviceInstrument"),
                                    ("MpeEnabled", True, "MPE")):
            tree, _, device = standalone(36)
            set_value(device, key, setting)
            set_value(device, "UserName", "DS Kick")
            with self.subTest(key=key), self.assertRaisesRegex(ConversionError, error):
                converted(tree)
        for field_name, setting, error in (("Name", "Pitch", "duplicate"),
                                           ("MinValue", -1, "parameter definition"),
                                           ("Timeable", 0.5, "integer"), ("Timeable", 2, "requires")):
            tree, _, device = standalone(36)
            set_value(parameter(device, "Click"), field_name, setting)
            with self.subTest(setting=setting), self.assertRaisesRegex(ConversionError, error):
                converted(tree)
        tree, track, device = standalone(36)
        automate(track, device, "Pitch", "FloatEvent", [(-1, 60), (1, 201)])
        with self.assertRaisesRegex(ConversionError, "automation for Pitch"):
            converted(tree)
        tree, _, device = standalone(36)
        device.find(PARAMETERS).remove(parameter(device, "Pitch"))
        with self.assertRaisesRegex(ConversionError, "missing DS Kick parameter Pitch"):
            converted(tree)

    def test_automated_macro_and_enum(self):
        tree = read(SET)
        track = tree.find(".//MidiTrack")
        inner = track.find(".//DrumBranch[@Id='42']//InstrumentGroupDevice")
        envelope(track, inner, "MacroControls.0", 930000, "FloatEvent", [(-1, 0), (4, 127)])
        device = inner.find(".//MxDeviceInstrument")
        automate(track, device, "Noise Color", "EnumEvent", [(-1, 0), (3, 1)])
        song = prepare(converted(tree))
        pad = next(c for c in song["tracks"][0]["instrument"]["chains"] if c["receive"] == 42)
        patch = pad["instrument"]["chains"][0]["instrument"]
        self.assertEqual(patch["automation"]["decay"], [[0, 0], [4, 100]])
        self.assertEqual(patch["automation"]["noiseColor"], [[0, 0], [3, 1]])

    def test_modulation_uses_max_range_instead_of_midi_mapping(self):
        tree, track, device = standalone(36)
        volume = parameter(device, "Volume").find("Timeable")
        self.assertEqual(value(volume, "MidiControllerRange/Max"), "1")
        ET.SubElement(volume, "ModulationTarget", Id="970001")
        clip_envelope(track.find(".//MidiClip"), "970001", [(0, 0), (1, -1)])
        patch = converted(tree)["tracks"][0]["instrument"]
        self.assertEqual(patch["modulation"]["volume"]["bounds"], [-70, 6])


class DrumSynthRender(unittest.TestCase):
    def test_disabled_and_simultaneous_hits(self):
        tree, _, device = standalone(36)
        set_value(device, "On", False)
        audio = render_audio(converted(tree), 48000, frames=12000)
        self.assertEqual(abs(audio).max(), 0)
        single = isolated(36, [(60, 100, 0, .01)])
        chord = isolated(36, [(72, 100, 0, .05), (48, 32, 0, .1)])
        np.testing.assert_array_equal(render_audio(single, 44100), render_audio(chord, 44100))

    def test_factory_pitch_velocity_and_retrigger(self):
        for rate in (44100, 48000):
            with self.subTest(rate=rate):
                audio = render_audio(isolated(36), rate)[:, 0]
                # The factory preview starts with a fast downward pitch sweep.
                zeros = np.flatnonzero(np.diff(np.signbit(audio)))
                early = zeros[zeros < rate*.020]
                self.assertGreater(len(early), 5)
                late = zeros[(zeros > rate*.16) & (zeros < rate*.46)]
                self.assertAlmostEqual(rate / (2*np.mean(np.diff(late))), 43.3, delta=.15)
                self.assertLess(np.max(abs(audio[-20:])), .0001)
                notes = [(36, 50, 0, .3), (84, 100, .2, .001)]
                strikes = render_audio(isolated(36, notes, phaseReset=1), rate)
                length = rate//10
                np.testing.assert_allclose(2*strikes[:length], strikes[length:2*length], atol=1e-6)

    def test_enum_step_switch_and_latched_decay(self):
        tree, track, device = standalone(42)
        automate(track, device, "Noise Color", "EnumEvent", [(-1, 0), (0, 0), (.1, 1)])
        envelope(track, device, "On", 900001, "BoolEvent", [(-1, True), (0, True), (.2, False), (.3, True)])
        song = converted(tree)
        item = song["tracks"][0]
        item["notes"] = [(60, 100, 0, .01)]
        audio = render_audio(song, 48000, frames=12000)
        white = render_audio(isolated(42), 48000, frames=12000)
        np.testing.assert_allclose(audio[:2400], white[:2400], atol=1e-6)
        self.assertGreater(np.std(audio[2400:4800] - white[2400:4800]), .001)
        self.assertEqual(abs(audio[4800:]).max(), 0)
        song = isolated(36)
        song["tracks"][0]["instrument"]["automation"] = {"decay": [[0, 0], [.2, 0], [.2, 100]]}
        audio = render_audio(song, 48000)
        self.assertGreater(abs(audio[:1500]).max(), .01)
        self.assertEqual(abs(audio[3000:]).max(), 0)

    def test_clap_width_clave_repeats_and_fm_extremes(self):
        mono = render_audio(isolated(39, spread=0), 48000)
        np.testing.assert_array_equal(mono[:, 0], mono[:, 1])
        stereo = render_audio(isolated(39, spread=100, sloppy=100), 48000)
        self.assertGreater(np.std(stereo[:, 0]-stereo[:, 1]), .001)
        clang = render_audio(isolated(50, clave=1, claveRepeat=100, decay=0), 48000, frames=21600)
        for onset in range(0, 18001, 3600):
            self.assertGreater(abs(clang[onset:onset+400]).max(), .04)
            self.assertEqual(abs(clang[onset+1800:onset+2400]).max(), 0)
        fm = render_audio(isolated(37, pitch=127, feedback=100, amount=100, tone=100), 44100)
        self.assertTrue(np.isfinite(fm).all())
        self.assertGreater(np.std(fm), .01)
        other = render_audio(isolated(37, pitch=127, feedback=100, amount=100, tone=100, modulation=0), 44100)
        self.assertGreater(np.std(fm-other), .01)

    def test_hat_choke_reopens_for_new_hit(self):
        song = parse(SET)
        track = song["tracks"][0]
        closed = next(c for c in track["instrument"]["chains"] if c["receive"] == 42)
        closed["instrument"]["chains"][0]["instrument"]["controls"]["volume"] = -70
        track["notes"] = [(46, 100, 0, .001), (42, 100, .08, .001), (46, 100, .16, .001)]
        audio = render_audio(song, 48000, frames=6000)
        self.assertGreater(np.std(audio[:1900]), .01)
        self.assertEqual(abs(audio[2000:3840]).max(), 0)
        self.assertGreater(np.std(audio[3840:]), .01)

    def test_relocated_rack_is_repeatable(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            convert(SET, folder / "initial")
            project = (folder / "initial").rename(folder / "moved")
            self.assertEqual(len(list((project / "runtime").glob("ds_*.dsp"))), 8)
            self.assertTrue((project / "runtime/drum_synth.lib").is_file())
            self.assertNotIn(".amxd", (project / "arrangement.json").read_text())
            render_cli(project, folder / "rack.wav", 48000, cwd=folder)
            data, _ = sf.read(folder / "rack.wav")
            self.assertTrue(np.isfinite(data).all())
            self.assertLess(abs(data).max(), 1)
            self.assertGreater(len(data), 48000*4)
            self.assertLess(abs(data[-100:]).max(), .0001)
            for start in range(0, 48000*4, 12000):
                self.assertGreater(np.std(data[start:start+1200]), .002)
            song = json.loads((project / "arrangement.json").read_text())
            np.testing.assert_array_equal(render_audio(song, 48000), data)


if __name__ == "__main__":
    unittest.main()
