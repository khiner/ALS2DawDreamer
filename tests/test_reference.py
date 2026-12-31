import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

from als2dawdreamer.convert import ConversionError, parse
from tests import FIXTURES
from tests.audio_compare import live_reference


class ReferenceSets(unittest.TestCase):
    def test_private_audio_requires_an_explicit_directory(self):
        with patch.dict(os.environ):
            os.environ.pop("A2DD_LIVE_REFERENCES", None)
            self.assertIsNone(live_reference("Drift", 44100))

    def test_requested_audio_requires_a_valid_stereo_export(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, A2DD_LIVE_REFERENCES=folder):
            path = Path(folder) / "48000" / "Probe.aif"
            path.parent.mkdir()
            with self.assertRaisesRegex(FileNotFoundError, "Probe.aif"):
                live_reference("Probe", 48000)
            audio = np.array([[.25, -.25], [0, .5]])
            for signal, rate in ((audio, 44100), (audio[:, 0], 48000), (audio * np.nan, 48000)):
                sf.write(path, signal, rate, format="AIFF", subtype="FLOAT")
                with self.assertRaisesRegex(ValueError, "stereo audio at 48000"):
                    live_reference("Probe", 48000)
            sf.write(path, audio, 48000, format="AIFF", subtype="FLOAT")
            np.testing.assert_array_equal(live_reference("Probe", 48000), audio)

    def test_device_pairs(self):
        folder = FIXTURES
        for name, control in (("Utility", "LegacyMode"), ("Operator", "Globals/NumVoices"),
                              ("Pitch", "RangeMode")):
            with self.subTest(device=name):
                song = parse(folder / "devices" / (name + ".als"))
                self.assertEqual(len(song["tracks"]), 1)
                with self.assertRaises(ConversionError) as error:
                    parse(folder / "negative" / (name + ".als"))
                self.assertIn(control, str(error.exception))
                self.assertIn("Sine A", str(error.exception))


if __name__ == "__main__":
    unittest.main()
