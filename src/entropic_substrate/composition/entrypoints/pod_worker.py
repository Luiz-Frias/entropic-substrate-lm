"""The pod worker's process entry: compose the reader identity once, then run the worker.

The worker's own main lives in the run layer, which may not import composition, so it cannot
compose the identity that four of its members' files belong to. This thin entry is where the
process starts instead: it composes the identity at call time (never at import) and hands it
to the worker main. Run as ``python -m entropic_substrate.composition.entrypoints.pod_worker``.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence

from entropic_substrate.composition.reader_root import load_readers
from entropic_substrate.kernel.runtime.logging import configure_logging
from entropic_substrate.ladder.run import worker_command


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    return worker_command.main(argv, readers=load_readers())


if __name__ == "__main__":
    sys.exit(main())
