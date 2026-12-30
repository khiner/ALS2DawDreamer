# Portable projects

`ableton2dawdreamer export SET OUTPUT` requires a new output directory. It writes `arrangement.json` and `assets.json`. The asset root defaults to the enclosing Live project or the Set's parent; use `--asset-root` when referenced files live elsewhere. Replay needs the same layout under its asset root, but not the original Set. Install with `python -m pip install .` for export only, or `python -m pip install '.[render]'` to render.

Export can save `--rate`, `--start-beat`, `--end-beat`, `--tail`, and `--frames` in the arrangement's `render` object. Render flags override them. See `ableton2dawdreamer render --help` for output and stem options, or [sfizz playback](README.md#sfizz) for plug-in requirements.

## Resolving saved paths in Python

When the Set and its assets come from different machines, pass `resolve_asset` and an explicit `asset_root` to `export`. The callback replaces local file lookup; it doesn't edit the Set. For example, use a catalog of known files rather than opening paths supplied by the Set:

```python
from pathlib import Path
from typing import Literal
from ableton2dawdreamer.portable import export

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

Keep the root stable during export. `ableton2dawdreamer.convert.parse` accepts the same keywords and returns an arrangement with resolved paths instead of writing portable JSON. Omitting the callback keeps the normal local lookup rules.

## Asset bindings

`assets.json` is a versioned map of asset IDs to root-relative POSIX paths and SHA-256 hashes:

```json
{"version": 1, "files": {"<id>": {"path": "samples/kick.wav", "sha256": "<sha256>"}}}
```

The arrangement references a file as `{"asset": "<id>"}`. References replace audio clip and instrument `sample` fields, `sfz` and `tuning_file` fields, and values in `sfz_dependencies` (whose keys are relative to the map). Only referenced files are read. Replay checks that they are inside the asset root and match their hashes.
