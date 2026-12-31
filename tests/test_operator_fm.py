"""Check Operator's four-oscillator routing and maximum feedback."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import soundfile as sf

from als2dawdreamer.convert import parse
from als2dawdreamer.runtime.render import render
from tests import FIXTURES
from tests.audio_compare import live_reference

RATE = 44100


class OperatorFmTests(unittest.TestCase):
    def test_four_oscillator_algorithms(self):
        # Fundamental, second and sixth harmonic amplitudes distinguish the 11 routings.
        amplitudes = [
            (.03722, .01250, .00100), (.03720, .01252, .00052), (.03703, .01255, .00223),
            (.03608, .01846, .00078), (.03669, .02026, .00117), (.05447, .00410, .00024),
            (.03591, .01861, .00018), (.03851, 0, 0), (.05593, 0, .00097),
            (.05612, 0, 0), (.05623, 0, .00194),
        ]
        self.check_harmonics("Operator Algorithms", dict(enumerate(amplitudes)), 220, .23, .60, .998)

    def test_maximum_feedback(self):
        self.check_harmonics("Operator FM Transfer", {10: (.02886, .01316, .00357)}, 440, .20, 1.40, .9998)

    def check_harmonics(self, name, cases, fundamental, begin, end, minimum):
        song = parse(FIXTURES / "instrument_probes" / f"{name}.als")
        self.assertEqual(len(song["tracks"]), 11)
        song["tracks"] = [song["tracks"][case] for case in cases]
        live = live_reference(f"{name} Excerpts", RATE)
        with TemporaryDirectory() as directory:
            output = Path(directory) / "fm.wav"
            render(song, output, RATE, tail=0)
            actual, _ = sf.read(output)
        # Private excerpts are packed in case order. The render keeps the original two-second slots.
        excerpt_start = 0
        for case, track in zip(cases, song["tracks"], strict=True):
            with self.subTest(case=track["name"]):
                frames = slice(round((2 * case + begin) * RATE), round((2 * case + end) * RATE))
                audio = actual[frames]
                window = np.hanning(len(audio))
                phase = 2j * np.pi * fundamental * np.arange(len(audio)) / RATE
                carriers = np.exp(-np.outer([1, 2, 6], phase))
                amplitudes = 2 * abs(carriers @ (audio * window[:, None])) / window.sum()
                for channel in amplitudes.T:
                    np.testing.assert_allclose(channel, cases[case], atol=.00004)
                if live is not None:
                    reference = live[excerpt_start:excerpt_start + len(audio)]
                    self.assertEqual(reference.shape, audio.shape)
                    excerpt_start += len(audio)
                    correlation = np.sum(reference * audio) / (np.linalg.norm(reference) * np.linalg.norm(audio))
                    self.assertGreater(correlation, minimum)
        if live is not None:
            self.assertEqual(excerpt_start, len(live))
