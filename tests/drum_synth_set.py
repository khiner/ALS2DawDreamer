"""Build an original 16-pad Drum Synth kit with one nested macro per pad."""

import xml.etree.ElementTree as ET

from tests import FIXTURES
from tests.live_set_xml import field, read, saved_device, set_value


# File sizes and CRCs identify the supported Max patches. All dial settings,
# pad assignments and macro ranges below are invented for these tests.
DRUMS = {
    "Kick": (97049, 17939, {"Attack": 9, "Decay": 23, "Envelope": 72, "Overdrive": 8,
                            "Overtone": 14, "PhaseReset": 0, "Pitch": 132, "Volume": -27, "Click": 0}),
    "Snare": (84135, 56065, {"Color": 46, "Decay": 32, "Filter Type": 2, "Tone": 57,
                             "Tune": 68, "Volume": -18}),
    "HH": (48253, 44977, {"Attack": 12, "Decay": 62, "Filter Slope": 1, "Noise Color": 0,
                          "Pitch": 39, "Tone": 59, "Volume": -15}),
    "Tom": (149956, 31393, {"Color": 22, "Decay": 36, "Pitch": 47, "Pitch Bend": 31,
                            "Tone": 27, "Volume": -32}),
    "Clap": (125453, 15179, {"Decay": 42, "Sloppy": 26, "Spread": 73, "Tail": 33,
                             "Tone": 62, "Tune": 38, "Volume": -10}),
    "FM": (74711, 4177, {"Amount": 29, "Decay": 28, "Feedback": 23, "Modulation": 49,
                         "Pitch": 71, "Tone": 81, "Volume": -14}),
    "Clang": (99786, 37078, {"1st Tone": 71, "2nd Tone": 29, "ClaveRepeat": 36, "Decay": 27,
                             "Filter": 58, "Noise": 19, "Pitch": 42, "Volume": -12, "Clave": 0}),
    "Cymbal": (82647, 58247, {"Decay": 19, "Pitch": 33, "Tone": 57, "Volume": -18}),
}

# Each pad maps one macro. Exercise both restricted and inverted ranges.
# Drum, destination, minimum, maximum, initial macro position (0 to 127).
PADS = (
    ("Kick", "Envelope", 18, 90, 95.25),
    ("Snare", "Tune", 36, 100, 63.5),
    ("HH", "Decay", 24, 100, 63.5),
    ("Tom", "Pitch", 23, 71, 63.5),
    ("Clap", "Tail", 56, 10, 63.5),
    ("FM", "Pitch", 50, 92, 63.5),
    ("Clang", "Filter", 35, 81, 63.5),
    ("Cymbal", "Tone", 88, 26, 63.5),
    ("Tom", "Pitch", 16, 64, 31.75),
    ("HH", "Decay", 12, 64, 31.75),
    ("FM", "Tone", 36, 92, 95.25),
    ("Kick", "Pitch", 88, 152, 31.75),
    ("Clang", "Noise", 8, 72, 95.25),
    ("Snare", "Color", 82, 26, 31.75),
    ("HH", "Decay", 46, 98, 95.25),
    ("Clap", "Spread", 91, 15, 95.25),
)

ENUMS = {"Click", "PhaseReset", "Filter Slope", "Noise Color", "Filter Type", "Clave"}
INTEGERS = {"Clap": {"Spread", "Tone"}, "Clang": {"1st Tone", "2nd Tone", "ClaveRepeat", "Filter", "Noise"},
            "FM": {"Amount", "Modulation"}}


def drum(name, pad=0):
    size, crc, settings = DRUMS[name]
    patch = saved_device("MxDeviceInstrument", {"On/Manual": True, "UserName": "", "MpeEnabled": False})
    ref = "PatchSlot/Value/MxPatchRef/FileRef/"
    path = f"Devices/Instruments/Drum Synth/DS {name}/Ableton Folder Info/DS {name}.amxd"
    for key, value in dict(RelativePathType=7, Type=2, RelativePath=path,
                           OriginalFileSize=size, OriginalCrc=crc).items():
        field(patch, ref + key, value)
    params = ET.SubElement(ET.SubElement(patch, "ParameterList"), "ParameterList")
    for i, (key, setting) in enumerate(settings.items()):
        kind = "Int" if key in INTEGERS.get(name, ()) else "Float"
        minimum, maximum = 0, 100
        if key in ENUMS:
            kind, maximum = "Enum", 2 if key == "Filter Type" else 1
        elif key == "Volume":
            minimum, maximum = -70, {"HH": 18, "Clap": 18, "Snare": 12}.get(name, 6)
        elif key == "Pitch":
            minimum, maximum = {"Kick": (30, 200), "FM": (12, 127)}.get(name, (0, 100))
        elif key == "Pitch Bend":
            maximum = 127
        param = ET.SubElement(params, f"MxD{kind}Parameter", Id=str(i))
        for tag, val in dict(Name=key, Index=i, MinValue=minimum, MaxValue=maximum).items():
            field(param, tag, val)
        target = ET.SubElement(param, "Timeable")
        if key == "Volume":
            field(target, "MidiControllerRange/Min", 0)
            field(target, "MidiControllerRange/Max", 1)
        field(target, "Manual", setting)
        ET.SubElement(target, "AutomationTarget", Id=str(700000 + 10 * pad + i))
    return patch


def branch(parent, tag, ident):
    node = ET.SubElement(parent, tag, Id=str(ident))
    for key, value in dict(Speaker=True, Volume=1, Panorama=0).items():
        field(node, f"MixerDevice/{key}/Manual", value)
    return node


def drum_set(solo=None):
    # Reuse only the track, clip and mixer structure of an existing MIDI Set.
    tree = read(FIXTURES / "devices/Operator.als")
    track = tree.find(".//MidiTrack")
    set_value(track, "DeviceChain/Mixer/Sends/TrackSendHolder/Send", 0)
    chain = track.find("DeviceChain/DeviceChain/Devices")
    clip = track.find(".//MidiClip")
    for key, value in (("CurrentStart", 0), ("CurrentEnd", 8), ("Loop/LoopEnd", 8), ("Loop/OutMarker", 8)):
        set_value(clip, key, value)
    keys = clip.find("Notes/KeyTracks")
    keys.clear()
    for i in range(len(PADS)):
        key = ET.SubElement(keys, "KeyTrack", Id=str(i))
        field(key, "MidiKey", 48 + i)
        ET.SubElement(ET.SubElement(key, "Notes"), "MidiNoteEvent", NoteId=str(i + 1),
                      Time=str(i / 2), Duration="0.125", Velocity="100", OffVelocity="64")
    if solo:
        chain[:] = [drum(solo)]
        return tree

    rack = saved_device("DrumGroupDevice", {"On": True})
    chain[:] = [rack]
    pads = ET.SubElement(rack, "Branches")
    devices = "DeviceChain/MidiToAudioDeviceChain/Devices"
    for pad, (name, destination, low, high, position) in enumerate(PADS, 48):
        outer = branch(pads, "DrumBranch", pad)
        field(outer, "BranchInfo/ReceivingNote", 128 - pad)
        field(outer, "BranchInfo/SendingNote", 60)
        field(outer, "BranchInfo/ChokeGroup", 3 if name == "HH" else 0)
        inner = saved_device("InstrumentGroupDevice", {"On": True, "ChainSelector": 0})
        field(inner, "MacroControls.0/Manual", position)
        field(outer, devices, "").append(inner)
        layer = branch(ET.SubElement(inner, "Branches"), "InstrumentBranch", 0)
        for path in ("ZoneSettings/KeyRange", "ZoneSettings/VelocityRange", "BranchSelectorRange"):
            for edge in ("Min", "CrossfadeMin", "Max", "CrossfadeMax"):
                field(layer, f"{path}/{edge}", 0 if edge.endswith("Min") else 127)
        patch = drum(name, pad)
        field(layer, devices, "").append(patch)
        target = patch.find(f".//Name[@Value='{destination}']/../Timeable")
        field(target, "KeyMidi/Channel", 16)
        field(target, "KeyMidi/NoteOrController", 0)
        field(target, "MidiControllerRange/Min", low)
        field(target, "MidiControllerRange/Max", high)
        set_value(target, "Manual", low + (high - low) * position / 127)
    return tree
