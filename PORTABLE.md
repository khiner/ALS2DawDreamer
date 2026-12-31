# Portable projects

`als2dawdreamer export SET OUTPUT` requires a new output directory. It writes `arrangement.json` and `assets.json`. The asset root defaults to the enclosing Live project or the Set's parent; use `--asset-root` when referenced files live elsewhere. Replay needs the same layout under its asset root, but not the original Set. Install with `python -m pip install .` for export only, or `python -m pip install '.[render]'` to render.

Export can save `--rate`, `--start-beat`, `--end-beat`, `--tail`, and `--frames` in the arrangement's `render` object. Render flags override them. See `als2dawdreamer render --help` for output and stem options, or [sfizz playback](README.md#sfizz) for plug-in requirements.

## Optional source timeline (Python)

```python
from als2dawdreamer.portable import export

export("song.als", "portable", include_metadata=True)
```

This writes `metadata.json` from the same Set parse, alongside the unchanged `arrangement.json` and `assets.json`. Replay doesn't use it. The default is still a two-file export. Example sidecar:

```json
{
  "version": 1,
  "meters": [{"beat": 0, "numerator": 7, "denominator": 8}],
  "locators": [{"beat": 3.5, "name": "Entry"}],
  "scale": {"enabled": true, "root": 7, "scale_id": "1"},
  "tracks": [{
    "id": "MidiTrack12", "name": "Keys", "muted": false,
    "clips": [{
      "id": "0", "name": "Phrase", "start": 3.5, "end": 10.5,
      "disabled": false, "loop": true, "loop_start": 0, "loop_end": 3.5,
      "start_relative": 0, "scale": null
    }]
  }]
}
```

- All positions use quarter-note beats, regardless of meter. `beat`, `start` and `end` are absolute, even for an excerpt. Clip intervals are `[start, end)`; gaps stay gaps. `loop_start` and `loop_end` are clip-local; `start_relative` is the signed offset from `loop_start`. Unwarped audio's local seconds are converted at the fixed Set tempo.
- `meters` follows the main mixer time signature, not clip grids. An explicit event at zero wins over the negative-time initial value, which wins over the manual setting. Subsequent changes keep their saved beats. Only opt-in export accepts this validated meter automation; tempo changes and other unsupported automation still fail.
- `tracks` follows the Set's track list, including groups, returns, muted tracks and tracks omitted from playback. String IDs match the corresponding portable tracks. Clip IDs are saved strings local to a track. Clips are original Arrangement placements in saved order, not Session slots, freeze recordings or expanded repetitions. `muted` reflects the saved track activator, not automation, solos, routing or actual audibility.
- Project and clip `scale` record the saved switch, root pitch class (0 = C) and Live scale ID string. A disabled switch can retain settings. No key is inferred or inherited. Missing values are `null`; no known meters or locators gives an empty list. Invalid numeric positions or unsupported meter events fail export rather than inventing timing.
- Treat saved names and IDs as untrusted text, not file paths, code or markup. The sidecar contains only the fields above, not device data, annotations or sample references.

## Resolving saved paths in Python

When the Set and its assets come from different machines, pass `resolve_asset` and an explicit `asset_root` to `export`. The callback replaces local file lookup; it doesn't edit the Set. For example, use a catalog of known files rather than opening paths supplied by the Set:

```python
from pathlib import Path
from typing import Literal
from als2dawdreamer.portable import export

catalog = {
    ("sample", "/old/kit/kick.wav"): Path("samples/kick.wav"),
    ("sfz", "/old/piano.sfz"): Path("piano/map.sfz"),
    ("tuning", "/old/scale.scl"): Path("tuning/scale.scl"),
}

def resolve_asset(*, kind: Literal["sample", "sfz", "tuning"], path: str,
                  relative_path: str | None) -> Path:
    return catalog[kind, path]

export("song.als", "portable", asset_root="library", resolve_asset=resolve_asset)
```

- For a native sample, `path` and `relative_path` are the unmodified Live FileRef `Path` and `RelativePath` strings. A missing `Path` gives `""`; a missing `RelativePath` gives `None`. For a stereo sfizz VST3 map or Scala tuning, `path` is the saved component string and `relative_path` is `None`.
- Return an existing regular file as a `Path` relative to `asset_root`. Absolute paths, `..` components and symlink escapes are rejected before reading the file. Raise an exception for unknown references. The converter never falls back to the saved paths. The same reference may be requested more than once.
- Supply each SFZ map with its includes and samples in their original relative layout under the root. The converter checks those dependencies itself; they don't trigger callbacks. Optional Live `.asd` analysis belongs beside the resolved sample. Simpler Snap can also estimate the endpoint without it.

Keep the root stable during export. `als2dawdreamer.convert.parse` accepts the same keywords and returns an arrangement with resolved paths instead of writing portable JSON. Omitting the callback keeps the normal local lookup rules.

## Asset bindings

`assets.json` is a versioned map of asset IDs to root-relative POSIX paths and SHA-256 hashes:

```json
{"version": 1, "files": {"<id>": {"path": "samples/kick.wav", "sha256": "<sha256>"}}}
```

The arrangement references a file as `{"asset": "<id>"}`. References replace audio clip and instrument `sample` fields, `sfz` and `tuning_file` fields, and values in `sfz_dependencies` (whose keys are relative to the map). Only referenced files are read. Replay checks that they are inside the asset root and match their hashes.
