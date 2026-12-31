"""Control-clock and accumulated phase regressions for the saved Operator bend."""
import unittest

import numpy as np

from als2dawdreamer.convert import parse
from tests import FIXTURES
from tests.audio_compare import live_reference
from tests.test_render import render_audio

SET = FIXTURES / "instrument_probes/Operator Pitch Bend.als"


class OperatorBendTests(unittest.TestCase):
    def test_pitch_bend_octaves_and_return_phase(self):
        song = parse(SET)
        for rate, phases in ((44100, (-86.39, -90.17, -101.59, -81.10)),
                             (48000, (-86.72, -90.88, -101.86, -67.50))):
            with self.subTest(rate=rate):
                audio = render_audio(song, rate, tail=0)
                self.assertEqual(audio.shape, (2 * rate, 2))
                n = round(.05 * rate)
                # A4, up an octave, down an octave, then back to A4 after the ramp.
                bends = ((.2, 440), (.75, 880), (1.2, 220), (1.78, 440))
                for (t, hz), phase in zip(bends, phases, strict=True):
                    start = round(t * rate)
                    window = np.hanning(n)
                    carrier = window * np.exp(-2j * np.pi * hz * np.arange(n) / rate)
                    signal = 2 * (carrier @ audio[start:start+n]) / window.sum()
                    np.testing.assert_allclose(abs(signal), .23916, atol=.0005)
                    np.testing.assert_allclose(np.angle(signal, deg=True), phase, atol=.15)
                reference = live_reference(SET.stem, rate)
                if reference is not None:
                    ratio = np.linalg.norm(audio - reference) / np.linalg.norm(reference)
                    self.assertLess(20 * np.log10(ratio), -55)

    def test_antialias_uses_project_rate_clock(self):
        for rate in (44100, 48000):
            with self.subTest(rate=rate):
                song = parse(SET)
                reference = live_reference(SET.stem, rate)
                if reference is None:
                    reference = render_audio(song, rate, tail=0)
                song["tracks"][0]["instrument"]["controls"]["opAntiAlias"] = 1
                audio = render_audio(song, rate, tail=0)
                n = round(.05 * rate)
                carrier = np.hanning(n) * np.exp(-2j*np.pi*440*np.arange(n)/rate)
                phase = []
                for t in (.2, 1.78):
                    start = round(t*rate)
                    section = slice(start, start+n)
                    phase.append(np.angle((carrier @ audio[section,0]) /
                                          (carrier @ reference[section,0]), deg=True))
                # Both windows have the same carrier and decimator delay.
                self.assertLess(abs(phase[1]-phase[0]), .5)
