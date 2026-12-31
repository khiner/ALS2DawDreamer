"""Estimate each sine's amplitude with and without a seventh note during release."""
import json
import os
from pathlib import Path

import numpy as np
import soundfile as sf

PITCHES = (60, 66, 72, 78, 84, 90, 96)


def measure(rate, audio_path):
    audio, sr = sf.read(audio_path)
    assert sr == rate
    return measure_audio(audio, rate)


def measure_audio(audio, sr):
    assert len(audio) >= round(3.55 * sr) and audio.shape[1] == 2

    def amplitudes(start, length=.02):
        frames = round(start * sr)
        time = np.arange(round(length * sr)) / sr
        omega = 2 * np.pi * 440 * 2 ** ((np.array(PITCHES) - 69) / 12)
        phase = time[:, None] * omega
        design = np.column_stack((np.sin(phase), np.cos(phase)))
        weights = np.hanning(len(time))
        coefficients = np.linalg.lstsq(design * weights[:, None],
                                       audio[frames:frames + len(time), 0] * weights, rcond=None)[0]
        return np.hypot(*np.split(coefficients, 2)).tolist()

    return {name: amplitudes(t) for name, t in (("held", .95), ("release_with_seventh", 1.020),
            ("release_without_seventh", 3.020), ("before_late_seventh", 3.47),
            ("late_seventh", 3.53))}


if __name__ == "__main__":
    root = os.environ.get("A2DD_LIVE_REFERENCES")
    if not root:
        raise SystemExit("Set A2DD_LIVE_REFERENCES to your private reference directory.")
    levels = {r: measure(r, Path(root) / str(r) / "Operator Release Voices.aif") for r in (44100, 48000)}
    print(json.dumps({"pitches": PITCHES, "amplitudes": levels}, indent=2))
