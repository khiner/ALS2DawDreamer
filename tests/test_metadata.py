"""Portable source timeline: use saved Sets, editing only temporary fixture copies."""

from copy import deepcopy
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from als2dawdreamer.convert import ConversionError
from als2dawdreamer.portable import export
from tests.audio_fixtures import arrangement_set
from tests.live_set_xml import FIXTURES, field, read, save, set_value


def mixer_events(main, parameter):
    target = main.find(f"DeviceChain/Mixer/{parameter}/AutomationTarget").get("Id")
    return next(env.find("Automation/Events") for env in main.findall("AutomationEnvelopes/Envelopes/*")
                if env.find("EnvelopeTarget/PointeeId").get("Value") == target)


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.folder / "source.als"
        self.output = self.folder / "portable"
        self.tree = read(FIXTURES / "devices/Operator.als")
        self.live = self.tree.find("LiveSet")
        self.main = self.live.find("MainTrack")

    def timeline(self):
        save(self.tree, self.source)
        export(self.source, self.output, include_metadata=True)
        return json.loads((self.output / "metadata.json").read_text())

    def test_one_parse_same_replay_inputs_and_untrimmed_audio_positions(self):
        source = arrangement_set(self.folder, midi=True)
        original = source.read_bytes()
        baseline = self.folder / "default"
        export(source, baseline, start_beat=2, end_beat=5)
        with patch.object(gzip, "open", wraps=gzip.open) as opened, patch.object(ET, "parse", wraps=ET.parse) as parsed:
            export(source, self.output, include_metadata=True, start_beat=2, end_beat=5)
        opened.assert_called_once_with(source.resolve())
        parsed.assert_called_once()
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual({p.name for p in baseline.iterdir()}, {"arrangement.json", "assets.json"})
        for file in baseline.iterdir():
            self.assertEqual(file.read_bytes(), (self.output / file.name).read_bytes())
        song = json.loads((self.output / "arrangement.json").read_text())
        metadata = json.loads((self.output / "metadata.json").read_text())
        self.assertEqual([track["id"] for track in metadata["tracks"]], [track["id"] for track in song["tracks"]])
        unwarped, warped = metadata["tracks"][1]["clips"]
        self.assertEqual((unwarped["start"], unwarped["end"], warped["start"], warped["end"]), (.25, 4, 4.5, 7.75))
        self.assertAlmostEqual(unwarped["loop_start"], .16 * 96 / 60)
        self.assertAlmostEqual(unwarped["loop_end"], 2.50375 * 96 / 60)
        self.assertAlmostEqual(warped["loop_start"], .32000005203130205)

    def test_main_meter_changes_and_locators_do_not_edit_the_arrangement(self):
        baseline = self.folder / "baseline"
        export(FIXTURES / "devices/Operator.als", baseline)
        events = mixer_events(self.main, "TimeSignature")
        events[0].set("Value", "200")  # Initial 3/4 supersedes the manual 4/4.
        ET.SubElement(events, "EnumEvent", Time="3", Value="303")
        ET.SubElement(events, "EnumEvent", Time="6.5", Value="400")
        label = '../outside/"\n<&> ♩'
        for time, name in [(6.5, label), (1.25, "")]:
            locator = ET.SubElement(self.live.find("Locators/Locators"), "Locator")
            field(locator, "Time", time)
            field(locator, "Name", name)
        metadata = self.timeline()
        self.assertEqual(metadata["version"], 1)
        self.assertEqual(metadata["meters"], [dict(beat=0, numerator=3, denominator=4),
                                              dict(beat=3, numerator=7, denominator=8),
                                              dict(beat=6.5, numerator=5, denominator=16)])
        self.assertEqual(metadata["locators"], [dict(beat=1.25, name=""), dict(beat=6.5, name=label)])
        for file in baseline.iterdir():
            self.assertEqual(file.read_bytes(), (self.output / file.name).read_bytes())
        with self.assertRaisesRegex(ConversionError, "unsupported track automation"):
            export(self.source, self.folder / "without metadata")

    def test_saved_scale_muted_source_and_disabled_clip_survive_pruning(self):
        set_value(self.live, "ScaleInformation/Root", 7)
        set_value(self.live, "ScaleInformation/Name", 1)
        track = deepcopy(self.live.find("Tracks/MidiTrack"))
        self.live.find("Tracks").append(track)
        track.set("Id", "123")
        set_value(track, "Name/EffectiveName", "Control")
        set_value(track, "DeviceChain/Mixer/Speaker", False)
        events = track.find("DeviceChain/MainSequencer/*/ArrangerAutomation/Events")
        clip = deepcopy(events[0])
        events.append(clip)
        clip.attrib.update(Id="45", Time="7.25")
        for key, setting in {"Name": "../cue", "Disabled": True, "CurrentStart": 7.25, "CurrentEnd": 12,
                             "Loop/LoopOn": True, "Loop/LoopStart": 1, "Loop/LoopEnd": 3, "Loop/StartRelative": -.5,
                             "IsInKey": False, "ScaleInformation/Root": 9, "ScaleInformation/Name": 2}.items():
            set_value(clip, key, setting)
        metadata = self.timeline()
        self.assertEqual(metadata["scale"], dict(enabled=True, root=7, scale_id="1"))
        song = json.loads((self.output / "arrangement.json").read_text())
        self.assertNotIn("MidiTrack123", [item["id"] for item in song["tracks"]])
        control = metadata["tracks"][-1]
        self.assertEqual((control["id"], control["name"], control["muted"]), ("MidiTrack123", "Control", True))
        first, second = control["clips"]
        self.assertEqual(first["end"], 5)
        self.assertEqual(second, dict(id="45", name="../cue", start=7.25, end=12, disabled=True, loop=True,
                                      loop_start=1, loop_end=3, start_relative=-.5,
                                      scale=dict(enabled=False, root=9, scale_id="2")))

    def test_missing_values_are_not_playback_defaults(self):
        for field_name in ("ScaleInformation", "InKey", "Locators"):
            self.live.remove(self.live.find(field_name))
        mixer = self.main.find("DeviceChain/Mixer")
        mixer.remove(mixer.find("TimeSignature"))
        clip = self.live.find("Tracks/MidiTrack/DeviceChain/MainSequencer/*/ArrangerAutomation/Events/MidiClip")
        for field_name in ("Name", "Disabled", "ScaleInformation", "IsInKey"):
            clip.remove(clip.find(field_name))
        del clip.attrib["Id"]
        metadata = self.timeline()
        self.assertEqual(metadata["meters"], [])
        self.assertEqual(metadata["locators"], [])
        self.assertIsNone(metadata["scale"])
        saved = metadata["tracks"][0]["clips"][0]
        for key in ("name", "disabled", "scale", "id"):
            self.assertIsNone(saved[key])

    def test_manual_meter_and_explicit_beat_zero(self):
        events = mixer_events(self.main, "TimeSignature")
        events.clear()
        ET.SubElement(events, "EnumEvent", Time="4", Value="100")
        self.assertEqual(self.timeline()["meters"], [dict(beat=0, numerator=4, denominator=4),
                                                     dict(beat=4, numerator=2, denominator=2)])
        self.output = self.folder / "zero"
        events.insert(0, ET.Element("EnumEvent", Time="0", Value="0"))
        self.assertEqual(self.timeline()["meters"], [dict(beat=0, numerator=1, denominator=1),
                                                     dict(beat=4, numerator=2, denominator=2)])

    def test_metadata_does_not_bypass_invalid_or_unsupported_automation(self):
        for parameter, kind, beat, setting, message in (
            ("TimeSignature", "EnumEvent", "2", "495", "time signature"),
            ("TimeSignature", "EnumEvent", "nan", "201", "nonfinite"),
            ("TimeSignature", "FloatEvent", "1", "201", "unsupported event"),
            ("Tempo", "FloatEvent", "1", "110", "requires a fixed tempo"),
        ):
            with self.subTest(parameter=parameter, kind=kind, beat=beat):
                events = mixer_events(self.main, parameter)
                event = ET.SubElement(events, kind, Time=beat, Value=setting)
                with self.assertRaisesRegex(ConversionError, message):
                    self.timeline()
                self.assertFalse(self.output.exists())
                events.remove(event)
