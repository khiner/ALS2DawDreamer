"""Check Simpler read speed under pitch bend and Re-Pitch."""

from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import soundfile as sf

from als2dawdreamer.convert import convert, parse
from als2dawdreamer.runtime.render import render
from tests import FIXTURES
from tests.test_render import render_cli


class SimplerPlaybackTests(unittest.TestCase):
    def test_bend_keeps_fractional_speed_late_in_a_sample(self):
        song = parse(FIXTURES / "devices/Simpler.als")
        track, = song["tracks"]
        track.update(notes=[(60, 100, 0, 4)], midi_controllers={"pitch_bend": [[0, 0], [2, 1], [4, 1]]})
        with TemporaryDirectory() as folder:
            source, output = Path(folder)/"tone.wav", Path(folder)/"render.wav"
            sf.write(source, .3*np.sin(2*np.pi*330*np.arange(4*48000)/48000), 48000)
            track["instrument"].update(sample=str(source), end=4*48000)
            for rate in (44100, 48000):
                render(song, output, rate, tail=0)
                audio = sf.read(output)[0][rate*3//2:rate*2, 0]
                peak = np.argmax(abs(np.fft.rfft(audio*np.hanning(len(audio)), 4*rate))) / 4
                self.assertAlmostEqual(peak, 440.5, delta=.25)

    def test_native_reverse_trigger_plays_the_saved_file_in_order(self):
        name = "Simpler Native Reverse Trigger"
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = shutil.copyfile(FIXTURES / "instrument_probes" / f"{name}.als", root / f"{name}.als")
            sample = root / "Simpler Native Reverse Assets" / name / "Glass R.wav"
            sample.parent.mkdir(parents=True)
            # Native reverse saves a reversed file. Reversing again would play the quiet step first.
            signal = np.zeros(14400)
            signal[3600:4800] = .25
            signal[8400:9600] = -.5
            signal[12000:13200] = .75
            sf.write(sample, signal[::-1], 48000, subtype="FLOAT")
            track, = parse(source)["tracks"]
            instrument = track["instrument"]
            self.assertFalse(instrument.get("reverse"))
            self.assertIn("warp_map", instrument)
            self.assertEqual(Path(instrument["sample"]), sample.resolve())
            project = root / "simpler"
            convert(source, project)
            sample.unlink()
            output = root / "reverse.wav"
            for rate in (44100, 48000):
                with self.subTest(rate=rate):
                    render_cli(project, output, rate, "--tail", "0", cwd=root)
                    actual, _ = sf.read(output)
                    self.assertEqual(actual.shape, (2 * rate, 2))
                    # The first two 25 ms steps double in length. The last shortens after the warp marker.
                    boundaries = [.05, .10, .20, .25, .376667, .3975]
                    for start, peak in ((0, .26923), (.7, .24838), (1.4, .21141)):
                        hit = actual[round(start * rate):round((start + .55) * rate)]
                        for channel in hit.T:
                            edges = np.flatnonzero(np.diff(abs(channel) > .01)) + 1
                            np.testing.assert_allclose(edges / rate, boundaries, atol=5 / rate)
                            centers = (edges[::2] + edges[1::2]) // 2
                            np.testing.assert_allclose(channel[centers], [peak, -2 * peak / 3, peak / 3], atol=.0001)
