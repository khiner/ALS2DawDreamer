"""One-shot scheduling and raw Max parameter domains for Live's Drum Synth family."""

from typing import NamedTuple

from . import dsp_file, noise_stream, timeline_frame


class Control(NamedTuple):
    name: str
    key: str
    low: int = 0
    high: int = 100
    type: str = "Float"


def percent(name):
    return Control(name, name.lower())


def volume(top=6):
    return Control("Volume", "volume", -70, top)


def menu(name, key, high=1):
    return Control(name, key, 0, high, "Enum")


def integral(name, key):
    return Control(name, key, type="Int")


# Keep the raw values until after macro and Arrangement interpolation. In
# particular, the saved Pitch on Kick and Volume on most devices are dial
# positions even though the endpoints are labeled in Hz and dB.
DECAY = percent("Decay")
PITCH = percent("Pitch")
TONE = percent("Tone")
CONTROLS = {
    "ds_kick": (percent("Attack"), DECAY, percent("Envelope"), percent("Overdrive"),
                percent("Overtone"), menu("PhaseReset", "phaseReset"), Control("Pitch", "pitch", 30, 200),
                volume(), menu("Click", "click")),
    "ds_hh": (percent("Attack"), DECAY, menu("Filter Slope", "filterSlope"),
              menu("Noise Color", "noiseColor"), PITCH, TONE, volume(18)),
    "ds_tom": (percent("Color"), DECAY, PITCH, Control("Pitch Bend", "pitchBend", 0, 127), TONE, volume()),
    "ds_snare": (percent("Color"), DECAY, menu("Filter Type", "filterType", 2),
                 TONE, percent("Tune"), volume(12)),
    "ds_cymbal": (DECAY, PITCH, TONE, volume()),
    "ds_clap": (DECAY, percent("Sloppy"), integral("Spread", "spread"), percent("Tail"),
                integral("Tone", "tone"), percent("Tune"), volume(18)),
    "ds_clang": (integral("1st Tone", "toneA"), integral("2nd Tone", "toneB"),
                 integral("ClaveRepeat", "claveRepeat"), DECAY, integral("Filter", "filter"),
                 integral("Noise", "noise"), PITCH, volume(), menu("Clave", "clave")),
    "ds_fm": (integral("Amount", "amount"), DECAY, percent("Feedback"), integral("Modulation", "modulation"),
              Control("Pitch", "pitch", 12, 127), TONE, volume()),
}

# Minimum duration, additional seconds at maximum decay and knob exponent.
# The same finite envelope bounds drive Faust and the host's tail estimate.
DURATIONS = {
    "ds_kick": (.055, 1.70, .8),
    "ds_hh": (.025, 1.65, 10/3),
    "ds_tom": (.055, 1.5, 1.2),
    "ds_snare": (.035, .95, 1),
    "ds_cymbal": (.09, 5.0, 1.25),
    "ds_clap": (.035, .95, 1),
    "ds_clang": (.035, 1.4, 2),
    "ds_fm": (.012, 2.0, 1.3),
}


def tail(kind, decay):
    if not 0 <= decay <= 100:
        raise ValueError(f"invalid {kind} decay {decay}")
    base, span, exponent = DURATIONS[kind]
    # Up to five extra clave strikes, or the last tap of the panned clap.
    extra = {"ds_clang": .375, "ds_clap": .065}.get(kind, 0)
    return base + span * (decay / 100)**exponent + extra


def source(kind, name):
    """Declare Faust sliders from the same domains used to import the Set."""
    definitions = ['active = hslider("active",1,0,1,1);', f'stream = {noise_stream(name)};']
    for control in CONTROLS[kind]:
        key, low, high = control.key, control.low, control.high
        step = 1 if control.type == "Enum" else .0001
        expression = f'hslider("{key}",{low},{low},{high},{step})'
        if control.type == "Int":
            expression = f"floor({expression}+.5)"
        definitions.append(f"{key} = {expression};")
    base, span, exponent = DURATIONS[kind]
    definitions.append(f"duration = {base} + {span} * pow(decay * .01, {exponent});")
    return "p = environment {\n" + "\n".join(definitions) + "\n};\n" + dsp_file(kind).read_text()


def strikes(notes, tempo, rate):
    """One velocity impulse per hit. Keep the strongest simultaneous strike."""
    import numpy as np

    scale = 60 * rate / tempo
    frames = [timeline_frame(note[2], scale) for note in notes]
    buffer = np.zeros((1, max(frames, default=0) + 1), dtype=np.float32)
    for frame, note in zip(frames, notes):
        buffer[0, frame] = max(buffer[0, frame], note[1] / 127)
    return buffer
