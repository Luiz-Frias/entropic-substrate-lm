"""The platform's spec door: its surface is in the submodules, each with its own ``__all__``.

This marker binds nothing, so importing the package costs nothing and widens no root.
"""

from __future__ import annotations

__all__: list[str] = []
