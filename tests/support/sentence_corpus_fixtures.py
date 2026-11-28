"""The tiny prepared sentence corpus several test modules share (importable by bare name)."""

from __future__ import annotations

from entropic_substrate.core.sentence.corpus import (
    PreparationSpec,
    PreparedCorpus,
    prepare_documents,
)
from entropic_substrate.core.sentence.records import SourceDocument
from entropic_substrate.core.sentence.segmentation import SegmentationPolicy

__all__ = ["corpus"]


def corpus() -> PreparedCorpus:
    return prepare_documents(
        [
            SourceDocument(
                f"fixture-{i}", f"Item {i} is here. This is next. Then it ends.", "tiny-v1"
            )
            for i in range(30)
        ],
        PreparationSpec(30, 10000, "tiny-v1", segmentation=SegmentationPolicy(64)),
    )
