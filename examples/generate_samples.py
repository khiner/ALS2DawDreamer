"""Synthesize the two original sounds used by the example Sets."""

from math import exp, sin, tau
from pathlib import Path
import struct
import wave

RATE = 48000
FRAMES = 14400


def glass(t):
    # A struck C4 with inharmonic partials that ring out at different rates.
    phase = tau * 440 * 2 ** (-9 / 12) * t
    body = .42 * exp(-10 * t) * sin(phase)
    rim = .18 * exp(-19 * t) * sin(2.73 * phase)
    shimmer = .11 * exp(-31 * t) * sin(5.18 * phase)
    return body + rim + shimmer, .91 * body + .67 * rim - shimmer


def knock(t):
    # A falling pitch with a short wooden click at the attack.
    phase = tau * (72 * t + 3 * (1 - exp(-88 * t)))
    body = .67 * exp(-21 * t) * sin(phase)
    click = .19 * exp(-290 * t) * sin(tau * 1340 * t)
    return body + click, .94 * body + .74 * click


def generate_samples(folder):
    folder.mkdir(exist_ok=True)
    for name, sound in (("Glass", glass), ("Knock", knock)):
        frames = bytearray()
        for i in range(FRAMES):
            gain = 32767 * min(1, i / 36, (FRAMES - 1 - i) / 960)
            left, right = sound(i / RATE)
            frames.extend(struct.pack("<hh", round(left * gain), round(right * gain)))
        with wave.open(str(folder / f"{name}.wav"), "wb") as output:
            output.setparams((2, 2, RATE, FRAMES, "NONE", "not compressed"))
            output.writeframes(frames)


if __name__ == "__main__":
    generate_samples(Path(__file__).resolve().parent / "Samples")
