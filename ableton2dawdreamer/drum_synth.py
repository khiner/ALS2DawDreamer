"""Read verified stock Max for Live Drum Synth instruments."""

from .live_xml import flag, integer, number, value
from .runtime.drum_synth import CONTROLS


# FileRef metadata from Live 12.4.17's factory DS Drum Rack.
PATCHES = {
    "DS Kick": (97049, 17939),
    "DS HH": (48253, 44977),
    "DS Tom": (149956, 31393),
    "DS Snare": (84135, 56065),
    "DS Cymbal": (82647, 58247),
    "DS Clap": (125453, 15179),
    "DS Clang": (99786, 37078),
    "DS FM": (74711, 4177),
}


def stock_name(device):
    if device.tag != "MxDeviceInstrument":
        return None
    ref = device.find("PatchSlot/Value/MxPatchRef/FileRef")
    if ref is None or value(ref, "RelativePathType", "") != "7" or value(ref, "Type", "") != "2":
        return None
    path = value(ref, "RelativePath", "")
    for name in PATCHES:
        if path == f"Devices/Instruments/Drum Synth/{name}/Ableton Folder Info/{name}.amxd":
            return name


def kind(name):
    return name.lower().replace(" ", "_")


def automation_fields(device):
    name = stock_name(device)
    if not name:
        return {}
    spec = {c.name: c for c in CONTROLS[kind(name)]}
    result = {"On": ("active", "BoolEvent")}
    ids = set()
    for param in device.findall("ParameterList/ParameterList/*"):
        ident = param.get("Id", "")
        if not ident.isdecimal() or ident in ids:
            raise ValueError(f"invalid or duplicate {name} parameter ID {ident}")
        ids.add(ident)
        control = spec.get(value(param, "Name", ""))
        if control is not None:
            path = f"ParameterList/ParameterList/*[@Id='{ident}']/Timeable"
            result[path] = control.key, "EnumEvent" if control.type == "Enum" else "FloatEvent"
    return result


def parse(device, automation):
    name = stock_name(device)
    if not name:
        return None
    ref = device.find("PatchSlot/Value/MxPatchRef/FileRef")
    size, crc = PATCHES[name]
    if value(ref, "OriginalFileSize", "") != str(size) or value(ref, "OriginalCrc", "") != str(crc):
        raise ValueError(f"unsupported {name} patch revision")
    if any(value(device, key, "false") == "true" for key in ("MpeEnabled", "MpeTuningEnabled")):
        raise ValueError(f"{name} MPE is unsupported")

    model = kind(name)
    remaining = {c.name: c for c in CONTROLS[model]}
    controls = {"active": flag(device, "On")}
    for param in device.findall("ParameterList/ParameterList/*"):
        label = value(param, "Name")
        knob = remaining.pop(label, None)
        if knob is None:
            raise ValueError(f"unknown or duplicate {name} parameter {label}")
        if (param.tag != f"MxD{knob.type}Parameter" or number(param, "MinValue") != knob.low
                or number(param, "MaxValue") != knob.high):
            raise ValueError(f"unsupported {name} parameter definition for {label}")
        if knob.type == "Enum" or (knob.type == "Int" and value(param, "Timeable/KeyMidi/Channel", "") != "16"):
            setting = integer(param, "Timeable", knob.high)
        else:
            setting = number(param, "Timeable", knob.low, knob.high)
        for _, target, *_ in (automation or {}).get(knob.key, ()):
            if not knob.low <= target <= knob.high:
                raise ValueError(f"invalid {name} automation for {label}")
        controls[knob.key] = setting
    # Grain Slap Kit saves the same Kick revision without this switch.
    if model == "ds_kick" and remaining.pop("PhaseReset", None):
        controls["phaseReset"] = 0
    if remaining:
        raise ValueError(f"missing {name} parameter {next(iter(remaining))}")
    return dict(kind=model, controls=controls)
