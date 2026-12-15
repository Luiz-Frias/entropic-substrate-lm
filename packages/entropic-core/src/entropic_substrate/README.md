# entropic-core: a member that holds no module yet

This directory is entropic-core's portion of the shared `entropic_substrate`
namespace (PEP 420, so there is no `__init__.py` here and there must never be
one). It holds this file and nothing importable.

Horizon M4 moves the residue's `core` package here whole. Until then the
residue's `src/entropic_substrate/core/__init__.py` makes `core` a regular
package, and a regular package's first directory wins whole, so a module placed
under `core/` here would not be importable. Nothing may be added under `core/`
in this member until that move lands; the test in `tests/unit` pins it.
