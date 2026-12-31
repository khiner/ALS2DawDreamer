"""Build temporary audio inputs for the two Arrangement test Sets."""

import shutil

import numpy as np
import soundfile as sf

from tests import FIXTURES


def arrangement_set(folder, *, midi=False):
    bank = folder / "Arrangement Audio Assets"
    bank.mkdir(parents=True)
    rate = 44100
    t = np.arange(4 * rate) / rate

    def write(name, left, right):
        sf.write(bank / f"{name} Holdout.wav", np.column_stack((left, right)), rate, subtype="FLOAT")

    if midi:
        name = "Arrangement Audio MIDI Holdout"
        pulse = .57 * np.sin(2 * np.pi * 120 * t) * np.exp(-11 * (t % .375))
        write("Trigger", pulse, .7 * pulse)
    else:
        name = "Arrangement Audio Holdout"
        sweep = 2 * np.pi * (174 * t + 91 * t**2)
        write("Chirp", .32 * np.sin(sweep), .19 * np.cos(sweep))
        phase = 2 * np.pi * 392 * t
        write("Sustain", .31 * np.sin(phase), .17 * np.cos(phase))
        # The Set maps the first three hits to warp markers and loops through them.
        hits = np.zeros_like(t)
        for seconds, gain in ((.42, .55), (.79, .46), (1.39, .62), (2.38, .51)):
            start = round(seconds * rate)
            hits[start:start+441] = gain * np.exp(-np.arange(441) / 29)
        write("Hits", hits, .65 * hits)

    source = FIXTURES / "sets" / f"{name}.als"
    return shutil.copyfile(source, folder / source.name)
