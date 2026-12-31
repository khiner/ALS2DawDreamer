"""Check Operator's clip controller lanes on a sounding voice."""

from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from als2dawdreamer.convert import convert
from tests import FIXTURES
from tests.audio_compare import live_reference, rms
from tests.test_render import render_cli


class OperatorAutomationTests(unittest.TestCase):
    def test_operator_midi_envelope_pitch_and_stereo_levels(self):
        name = "Operator MIDI Envelopes"
        path = FIXTURES / "instrument_probes" / f"{name}.als"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / "controller"
            convert(path, project)
            for rate in (44100, 48000):
                with self.subTest(rate=rate):
                    output = root / "controller.wav"
                    render_cli(project, output, rate)
                    live = live_reference(name, rate)
                    actual = sf.read(output)[0]
                    for start, left, right in ((.3, .12018, 0), (.53, .12013, 0), (1.53, .07544, 0),
                                               (2.53, .03433, .11518), (3.03, .12007, .00535)):
                        section = slice(round(start*rate), round((start+.06)*rate))
                        levels = rms(actual[section])
                        np.testing.assert_allclose(levels, [left, right], atol=.0003)
                        if live is not None:
                            np.testing.assert_allclose(levels, rms(live[section]), atol=.0003)
                    segment = actual[round(.53*rate):round(.61*rate), 0]
                    bins = np.fft.rfftfreq(16*rate, 1/rate)
                    spectrum = np.fft.rfft(segment*np.hanning(len(segment)), 16*rate)
                    self.assertAlmostEqual(bins[np.argmax(np.abs(spectrum))], 636.13, delta=.3)
