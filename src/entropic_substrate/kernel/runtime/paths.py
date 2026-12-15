"""Layout-invariant repo-root and source-root resolvers (E-3/DN-8).

The five depth-derived ``Path(__file__).resolve().parents[n]`` anchors this
module replaces do not share one semantic: two resolve to the REPO ROOT
(the directory containing both ``src/`` and ``configs/``) and one resolves
to the SOURCE ROOT (the directory that directly contains the
``entropic_substrate`` package -- one level deeper). This module exposes
both, named, rather than one resolver misapplied at the wrong depth.

Anchored on the file origin of ``entropic_substrate.kernel``, a regular package
that this module's own import chain loads, and never on this module's own
``__file__`` depth: ``paths.py`` itself relocates under
``entropic_substrate.kernel.runtime`` at a later phase (``tools/mapping.json``),
and a self-depth anchor would silently return the wrong root the moment that
move happens -- reintroducing the exact defect class this module exists to
retire, one level of indirection later. The import below is a real, static,
grimp-visible ``from entropic_substrate import kernel`` line (never a
string-only ``importlib`` form), consistent with the ratified shim-form ruling.

RETRACTED 2026-12-05 (FOR-1897, house rule 4): "Anchored on the package
``__init__``". The package root stopped being a regular package on that date
(PEP 420: ``src/entropic_substrate/__init__.py`` is deleted so that several
workspace members can contribute directories to one import root), and a
namespace package has no file of its own. MEASURED 2026-12-08 with the file
deleted (``tests/repo/test_namespace_root.py``): the root module's file origin
is ``None``, and its ``__path__`` lists one entry per directory on the import
path, in path order, so a pick from it would depend on which contributor Python
lists first. The anchor is ``entropic_substrate.kernel``
instead, which only the residue holds. When that layer moves out of the residue
the anchor needs a re-anchor, and ``tests/repo/test_namespace_root.py`` fails
until it has one.

Both resolvers are strict: they raise when the package cannot be located and
carry no CWD, environment, or heuristic fallback. Any such fallback belongs
at the calling site (``config.configs_dir()``, ``sinks._default_enwik8_dvc_pointer()``),
never inside these primitives -- a fallback here would let a fail-closed
guard silently accept an unbound tree whose CWD happens to match the bound
repo root.
"""

from __future__ import annotations

from pathlib import Path

from entropic_substrate import kernel


class RepoLayoutError(RuntimeError):
    """Raised when the installed package's on-disk layout cannot be resolved."""


def _package_dir() -> Path:
    anchor_file = getattr(kernel, "__file__", None)
    if not anchor_file:
        raise RepoLayoutError(
            "the kernel layer has no file origin; cannot resolve the package layout"
        )
    anchor = Path(anchor_file).resolve()
    package_dir = anchor.parent.parent
    if package_dir.is_symlink() or not package_dir.is_dir():
        raise RepoLayoutError(
            f"entropic_substrate package directory is not a real directory: {package_dir}"
        )
    if package_dir.name != "entropic_substrate" or anchor.parent.name != "kernel":
        raise RepoLayoutError(
            f"the kernel layer is not directly under an entropic_substrate directory: {anchor}"
        )
    return package_dir


def source_root() -> Path:
    """The directory that directly contains the ``entropic_substrate`` package.

    This is the anchor ``analysis/d1_reader_source_closure.py`` requires:
    ``_source_root()`` hard-requires ``<root>/entropic_substrate`` to be a
    real, non-symlink directory. Passing the repo root there raises.
    """
    return _package_dir().parent


def repo_root() -> Path:
    """The repository root: the directory containing ``src/`` and ``configs/``.

    Assumes the standard ``<repo_root>/src/entropic_substrate`` source
    layout; an installed package sitting elsewhere (not under a ``src/``
    directory) is out of scope for this resolver -- callers that must
    tolerate that case keep their own CWD fallback.
    """
    return source_root().parent
