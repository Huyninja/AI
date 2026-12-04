"""Offline TFT Set 19 (patch 19.1) shop and economy experiments.

``LOADED`` binds provenance to the code that runs. A meta-path hook hashes each ``tft_set19`` submodule from the
source bytes it compiles, at the moment the module is executed, so the fingerprint is the same whatever the import
order or later edits on disk (``four_unit_v2.changed_sources`` compares the two). ``.pyc`` caches are bypassed for
this package, so a module is never executed from bytes other than the ones hashed.
"""

from __future__ import annotations

import hashlib
import importlib.abc
import importlib.machinery
import sys
from pathlib import Path

__version__ = "0.1.0"

_PKG = Path(__file__).resolve().parent
_ROOT = _PKG.parent
# repo-relative source path -> sha256 of the (LF-normalised) bytes this interpreter executed for that module
LOADED: dict[str, str] = {}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _rel(path: str) -> str:
    try:
        return Path(path).resolve().relative_to(_ROOT).as_posix()
    except ValueError:
        return Path(path).as_posix()


class _HashingLoader(importlib.machinery.SourceFileLoader):
    """Compile a module from the exact bytes it hashes (one read)."""

    def get_code(self, fullname):
        path = self.get_filename(fullname)
        data = self.get_data(path)
        LOADED[_rel(path)] = _digest(data)
        return self.source_to_code(data, path)


class _HashingFinder(importlib.abc.MetaPathFinder):
    tft_set19_hashing = True

    def find_spec(self, fullname, path, target=None):
        if not fullname.startswith(__name__ + "."):
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
        if spec is not None and type(spec.loader) is importlib.machinery.SourceFileLoader \
                and Path(spec.origin).resolve().is_relative_to(_PKG):
            spec.loader = _HashingLoader(fullname, spec.origin)
        return spec


def _own_source() -> None:
    loader = getattr(__spec__, "loader", None)
    LOADED[_rel(__file__)] = _digest(loader.get_data(__file__) if hasattr(loader, "get_data")
                                     else Path(__file__).read_bytes())


_own_source()
if not any(getattr(f, "tft_set19_hashing", False) for f in sys.meta_path):
    sys.meta_path.insert(0, _HashingFinder())
