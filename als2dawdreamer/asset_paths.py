"""Root-relative file checks shared by Live lookup and portable bindings."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol


class AssetResolver(Protocol):
    def __call__(self, *, kind: Literal["sample", "sfz", "tuning"], path: str,
                 relative_path: str | None) -> Path: ...


def _resolve(path):
    try:
        return path.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise ValueError(f"cannot resolve {path}: {error}") from error


def root_dir(asset_root):
    if asset_root is None:
        raise ValueError("resolve_asset requires an explicit asset_root")
    root = _resolve(Path(asset_root))
    if not root.is_dir():
        raise ValueError(f"asset root is not a directory: {root}")
    return root


def file_under_root(root, path):
    resolved = _resolve(path)
    if not resolved.is_relative_to(root):
        raise ValueError(f"asset escapes asset root: {path}")
    if not resolved.is_file():
        raise ValueError(f"asset is not a regular file: {path}")
    return resolved


def relative_parts(path):
    if not isinstance(path, str) or any(char in path for char in "\\:\x00"):
        raise ValueError(f"expected a root-relative POSIX asset path: {path!r}")
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"expected a root-relative POSIX asset path: {path!r}")
    return parts


@dataclass(frozen=True)
class AssetLookup:
    """Replace the Set path during parsing so local lookup cannot be a fallback."""

    root: Path
    resolve_asset: AssetResolver

    def resolve(self, kind, path, relative_path=None):
        relative = self.resolve_asset(kind=kind, path=path, relative_path=relative_path)
        if not isinstance(relative, Path):
            raise ValueError("resolve_asset must return a root-relative Path")
        return file_under_root(self.root, self.root.joinpath(*relative_parts(relative.as_posix())))
