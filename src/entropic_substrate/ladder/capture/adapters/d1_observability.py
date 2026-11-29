"""Journal-first D1 observation seam over the authoritative run journal.

Deleted 2026-11-27 (D22, FOR-1762): ``D1MlflowObserver``, ``D1MlflowMetricClient`` and
``D1EventMetricExtractor``, with their ``mlflow_strict`` and ``d1_tracking`` companions;
none had a production constructor. ``D1JournalObserver``, the null observer and
``ObservedD1Journal`` stay and are unchanged.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

from entropic_substrate.ladder.capture.records.d1_journal import (
    AuthoritativeRunJournal,
    JournalTailQuarantineReceipt,
    read_journal,
)
from entropic_substrate.ladder.capture.records.d1_journal_values import (
    D1JournalEvent,
    FrozenJson,
    JournalCheckpointState,
)

__all__ = [
    "AuthoritativeJournalOnlyObserver",
    "D1JournalObserver",
    "ObservedD1Journal",
]


class AuthoritativeJournalOnlyObserver:
    """Explicit null projection; the durable journal remains authoritative."""

    def observe(self, event: D1JournalEvent) -> None:
        del event


@runtime_checkable
class D1JournalObserver(Protocol):
    """Synchronous observer called only after a journal event is durable."""

    def observe(self, event: D1JournalEvent) -> None: ...


def _require_observer(observer: object) -> D1JournalObserver:
    if not isinstance(observer, D1JournalObserver):
        raise TypeError("observer must implement D1JournalObserver")
    return observer


class ObservedD1Journal:
    """Facade enforcing durable journal append before synchronous observation."""

    __slots__ = ("_journal", "_observer", "_path")

    def __init__(
        self,
        journal: AuthoritativeRunJournal,
        path: str | Path,
        observer: D1JournalObserver,
    ) -> None:
        if type(journal) is not AuthoritativeRunJournal:
            raise TypeError("journal must be an AuthoritativeRunJournal")
        self._journal = journal
        self._path = Path(path)
        self._observer = _require_observer(observer)

    @classmethod
    def fresh(
        cls,
        path: str | Path,
        start: D1JournalEvent,
        *,
        observer: D1JournalObserver,
    ) -> ObservedD1Journal:
        """Create, synchronize, then observe the canonical ``run_start`` event."""
        checked = _require_observer(observer)
        journal = AuthoritativeRunJournal.fresh(path, start)
        observed = cls(journal, path, checked)
        try:
            checked.observe(start)
        except BaseException:
            journal.close()
            raise
        return observed

    @classmethod
    def resume(
        cls,
        path: str | Path,
        checkpoint: JournalCheckpointState,
        *,
        checkpoint_sha256: str,
        segment_provenance: Mapping[str, FrozenJson],
        quarantine_path: Path | None = None,
        observer: D1JournalObserver,
    ) -> ObservedD1Journal:
        """Resume durably, then observe the journal-created ``run_resume`` event."""
        checked = _require_observer(observer)
        journal = AuthoritativeRunJournal.resume(
            path,
            checkpoint,
            checkpoint_sha256=checkpoint_sha256,
            segment_provenance=segment_provenance,
            quarantine_path=quarantine_path,
        )
        observed = cls(journal, path, checked)
        try:
            checked.observe(read_journal(path)[-1])
        except BaseException:
            journal.close()
            raise
        return observed

    @property
    def state(self) -> JournalCheckpointState:
        return self._journal.state

    @property
    def tail_quarantine(self) -> JournalTailQuarantineReceipt | None:
        return self._journal.tail_quarantine

    @property
    def latest_checkpoint_sha256(self) -> str | None:
        return self._journal.latest_checkpoint_sha256

    def append(self, event: D1JournalEvent) -> JournalCheckpointState:
        state = self._journal.append(event)
        self._observer.observe(event)
        return state

    def append_checkpoint(self, checkpoint_sha256: str) -> JournalCheckpointState:
        state = self._journal.append_checkpoint(checkpoint_sha256)
        self._observer.observe(read_journal(self._path)[-1])
        return state

    def close(self) -> None:
        self._journal.close()

    def __enter__(self) -> ObservedD1Journal:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
