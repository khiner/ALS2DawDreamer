"""Source Arrangement metadata, independent of the playback graph."""

import math

from .live_xml import automation_point, flag, integer, number, value


def _optional(read, node, path, *args):
    if node.find(path) is not None:
        return read(node, path, *args)


def _switch(node, path):
    if node.find(path) is not None:
        return bool(flag(node, path))


def _scale(node, field):
    enabled = _switch(node, field)
    if enabled is None and node.find("ScaleInformation") is None:
        return None
    return dict(enabled=enabled, root=_optional(integer, node, "ScaleInformation/Root", 11),
                scale_id=_optional(value, node, "ScaleInformation/Name"))


def _meter(beat, index):
    # Live 12 enumerates 1..99 for each denominator: 1, 2, 4, 8, 16.
    if not 0 <= index <= 494:
        raise ValueError("invalid time signature index")
    power, numerator = divmod(int(index), 99)
    return dict(beat=beat, numerator=numerator + 1, denominator=2**power)


def _meter_envelope(main, path):
    target = main.find(path + "/AutomationTarget")
    if target is None or not target.get("Id"):
        return None
    target_id = target.get("Id")
    if any(node is not target and node.get("Id") == target_id for node in main.iter("AutomationTarget")):
        raise ValueError("ambiguous time signature target")
    matches = [env for env in main.iterfind("AutomationEnvelopes/Envelopes/AutomationEnvelope")
               if value(env, "EnvelopeTarget/PointeeId") == target_id]
    if len(matches) > 1:
        raise ValueError("duplicate time signature envelope")
    return matches[0] if matches else None


def meter_map(main):
    """Return the validated non-audio envelope and its effective meter events."""
    path = "DeviceChain/Mixer/TimeSignature"
    envelope = _meter_envelope(main, path)
    changes = []
    initial = None
    if envelope is not None:
        for event in envelope.iterfind("Automation/Events/*"):
            beat, index = automation_point(event, "time signature", "EnumEvent")
            if beat < 0:
                if initial is not None or changes:
                    raise ValueError("invalid initial time signature")
                initial = _meter(0, index)
            else:
                if changes and beat < changes[-1]["beat"]:
                    raise ValueError("unordered time signature changes")
                changes.append(_meter(beat, index))
    if not changes or changes[0]["beat"] > 0:
        parameter = main.find(path)
        if initial is None and parameter is not None and (
                parameter.find("Manual") is not None or "Value" in parameter.attrib):
            initial = _meter(0, integer(main, path, 494))
        if initial is not None:
            changes.insert(0, initial)
    return envelope, changes


def source_metadata(live, meters, tracks):
    locators = [dict(beat=number(item, "Time"), name=_optional(value, item, "Name"))
                for item in live.iterfind("Locators/Locators/Locator")]
    return dict(version=1, meters=meters, locators=sorted(locators, key=lambda item: item["beat"]),
                scale=_scale(live, "InKey"), tracks=list(tracks))


def track_metadata(track):
    speaker = _switch(track, "DeviceChain/Mixer/Speaker")
    return dict(id=track.tag + track.get("Id") if track.get("Id") is not None else None,
                name=_optional(value, track, "Name/EffectiveName"),
                muted=None if speaker is None else not speaker, clips=[])


def clip_metadata(event, tempo):
    clip = event.node
    # Only unwarped audio stores local loop coordinates in seconds.
    warped = clip.tag == "MidiClip" or _switch(clip, "IsWarped")

    def local_beat(field):
        position = _optional(number, clip, "Loop/" + field)
        if position is None or warped is None:
            return None
        beat = position if warped else position * (tempo / 60)
        if not math.isfinite(beat):
            raise ValueError("nonfinite clip position")
        return beat

    start, end = event.bounds
    return dict(id=clip.get("Id"), name=_optional(value, clip, "Name"), start=start, end=end,
                disabled=_switch(clip, "Disabled"), loop=_switch(clip, "Loop/LoopOn"),
                loop_start=local_beat("LoopStart"), loop_end=local_beat("LoopEnd"),
                start_relative=local_beat("StartRelative"), scale=_scale(clip, "IsInKey"))
