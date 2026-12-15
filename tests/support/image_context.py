"""The image build context, read from the files that define it.

Three standing tests need the same three readings and must never keep a second
literal list of any of them: ``tests/repo/test_image_context.py`` (the context
copy list against the source attestation table and the member table),
``tests/repo/test_image_install_resolution.py`` (the install step's resolution
against the context the copy list describes) and
``tests/repo/test_image_member_import_gap.py`` (the members that are copied but
not importable).

What is read, and how:

- ``parse_containerfile``: the training image's instructions, FAIL CLOSED. Comments
  and blank lines are skipped and backslash continuations joined. ``COPY --from=``
  is not a context copy. A context ``ADD``, a JSON-array ``COPY``, a heredoc, a
  glob source, a flag on a context ``COPY`` or an instruction this reader does not
  know is refused by name: a reader that skips what it does not understand turns a
  future ``ADD`` into a green test.
- ``IgnoreRules``: the ignore file in the build tool's grammar. Paths are anchored
  at the context root, ``*`` stops at ``/``, ``**`` crosses it, a pattern excludes a
  path when it matches the path or any ancestor directory, ``!`` re-includes and the
  last match wins. A character class or an escape is refused by name.
- ``has_code``: whether a Python module holds anything beyond an inert package marker.

Standard library only.
"""

from __future__ import annotations

import ast
import re
import shlex
import subprocess  # nosec B404 -- fixed git argv, no shell
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

__all__ = [
    "ContextCopy",
    "IgnoreRules",
    "ImageFile",
    "ImageUnreadable",
    "covering_copies",
    "has_code",
    "install_targets",
    "is_under",
    "landing",
    "normalize",
    "parse_containerfile",
    "project_install",
    "pythonpath_entries",
    "tracked_files",
]


class ImageUnreadable(ValueError):
    """A construct the reader does not model; refused by name, never skipped."""


@dataclass(frozen=True, slots=True)
class ContextCopy:
    """One ``COPY`` from the build context: its sources, destination and place in order."""

    order: int
    sources: tuple[str, ...]
    destination: str
    text: str


@dataclass(frozen=True, slots=True)
class Run:
    """One ``RUN``: its place in instruction order and its command text."""

    order: int
    command: str


@dataclass(frozen=True, slots=True)
class ImageFile:
    """The instructions of the training image that the tests read."""

    workdir: str
    copies: tuple[ContextCopy, ...]
    runs: tuple[Run, ...]
    pythonpath: str | None


_KNOWN = frozenset(
    {
        "ARG",
        "CMD",
        "ENTRYPOINT",
        "ENV",
        "EXPOSE",
        "HEALTHCHECK",
        "LABEL",
        "ONBUILD",
        "SHELL",
        "STOPSIGNAL",
        "USER",
        "VOLUME",
    }
)
_GLOB = re.compile(r"[*?\[]")


def tracked_files(root: Path) -> list[str]:
    """Every path git tracks under ``root``: the one definition of "what the commit holds"."""
    listing = subprocess.run(  # nosec B603 B607 -- git from PATH, fixed argv
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True, text=True
    ).stdout
    return [name for name in listing.split("\0") if name]


def normalize(path: str) -> str:
    """A context-relative path in one spelling: no ``./``, no trailing slash, ``.`` for root."""
    parts = [part for part in PurePosixPath(path).parts if part not in {"", "."}]
    return "/".join(parts) or "."


def is_under(path: str, prefix: str) -> bool:
    """Whether ``path`` is ``prefix`` or lies below it, by whole components."""
    path, prefix = normalize(path), normalize(prefix)
    return prefix == "." or path == prefix or path.startswith(prefix + "/")


def _logical_lines(text: str) -> list[str]:
    """Instructions: comments dropped, backslash continuations joined."""
    joined: list[str] = []
    pending = ""
    for raw in text.splitlines():
        stripped = raw.strip()
        if not pending and (not stripped or stripped.startswith("#")):
            continue
        if pending and stripped.startswith("#"):
            continue
        if stripped.endswith("\\"):
            pending += stripped[:-1].rstrip() + " "
            continue
        joined.append((pending + stripped).strip())
        pending = ""
    if pending:
        joined.append(pending.strip())
    return joined


def _absolute(workdir: str, path: str) -> str:
    return str(PurePosixPath(path) if path.startswith("/") else PurePosixPath(workdir) / path)


def parse_containerfile(text: str) -> ImageFile:
    """Read ``text`` fail closed; see the module docstring for what is refused."""
    workdir = "/"
    copies: list[ContextCopy] = []
    runs: list[Run] = []
    pythonpath: str | None = None
    stages = 0
    for order, line in enumerate(_logical_lines(text)):
        keyword, _, rest = line.partition(" ")
        keyword = keyword.upper()
        rest = rest.strip()
        if "<<" in rest and keyword in {"COPY", "ADD", "RUN"}:
            message = f"a heredoc on a {keyword} is not modelled: {line!r}"
            raise ImageUnreadable(message)
        if keyword == "FROM":
            stages += 1
            if stages > 1:
                message = f"more than one build stage is not modelled: {line!r}"
                raise ImageUnreadable(message)
        elif keyword == "WORKDIR":
            workdir = _absolute(workdir, rest)
        elif keyword == "ADD":
            message = f"a context ADD is not modelled; use COPY: {line!r}"
            raise ImageUnreadable(message)
        elif keyword == "COPY":
            copy = _parse_copy(order, rest, workdir, line)
            if copy is not None:
                copies.append(copy)
        elif keyword == "RUN":
            runs.append(Run(order, rest))
        elif keyword == "ENV":
            value = _env_value(rest, "PYTHONPATH")
            pythonpath = value if value is not None else pythonpath
        elif keyword not in _KNOWN:
            message = f"an instruction this reader does not know: {line!r}"
            raise ImageUnreadable(message)
    return ImageFile(workdir=workdir, copies=tuple(copies), runs=tuple(runs), pythonpath=pythonpath)


def _parse_copy(order: int, rest: str, workdir: str, line: str) -> ContextCopy | None:
    if rest.startswith("["):
        message = f"a JSON-array COPY is not modelled: {line!r}"
        raise ImageUnreadable(message)
    tokens = shlex.split(rest)
    flags = [token for token in tokens if token.startswith("--")]
    if any(flag.startswith("--from=") for flag in flags):
        return None
    if flags:
        message = f"a flag on a context COPY is not modelled: {line!r}"
        raise ImageUnreadable(message)
    if len(tokens) < 2:
        message = f"a COPY needs a source and a destination: {line!r}"
        raise ImageUnreadable(message)
    *sources, destination = tokens
    for source in sources:
        if _GLOB.search(source) or normalize(source) == "." or source.startswith(("/", "..")):
            message = f"a glob, root or escaping COPY source is not modelled: {line!r}"
            raise ImageUnreadable(message)
    if len(sources) > 1 and not destination.endswith("/"):
        message = f"several COPY sources need a destination ending in a slash: {line!r}"
        raise ImageUnreadable(message)
    return ContextCopy(
        order=order,
        sources=tuple(normalize(source) for source in sources),
        destination=_absolute(workdir, destination) + ("/" if destination.endswith("/") else ""),
        text=line,
    )


def _env_value(rest: str, name: str) -> str | None:
    """The value ``ENV`` gives ``name``, or ``None`` when it does not set it."""
    tokens = shlex.split(rest)
    pairs: list[tuple[str, str]] = []
    if tokens and "=" in tokens[0]:
        for token in tokens:
            key, _, assigned = token.partition("=")
            pairs.append((key, assigned))
    elif len(tokens) >= 2:
        pairs = [(tokens[0], " ".join(tokens[1:]))]
    value: str | None = None
    for key, assigned in pairs:
        if key == name:
            if "$" in assigned:
                message = f"a substituted {name} is not modelled: {rest!r}"
                raise ImageUnreadable(message)
            value = assigned
    return value


def pythonpath_entries(image: ImageFile) -> tuple[str, ...]:
    """The ``PYTHONPATH`` directories the image ends with, absolute."""
    if image.pythonpath is None:
        return ()
    return tuple(entry for entry in image.pythonpath.split(":") if entry)


def landing(copy: ContextCopy, path: str, tracked: Sequence[str]) -> str:
    """Where context path ``path`` (at or under one source of ``copy``) lands in the image.

    A directory source copies its CONTENTS to the destination; a file source lands at
    the destination, or inside it when the destination ends in a slash. A source is a
    directory when ``tracked`` holds a path below it.
    """
    for source in copy.sources:
        if not is_under(path, source):
            continue
        directory = any(is_under(name, source) and normalize(name) != source for name in tracked)
        base = copy.destination
        if directory:
            remainder = normalize(path)[len(source) :].lstrip("/")
            return str(PurePosixPath(base) / remainder) if remainder else base.rstrip("/")
        if base.endswith("/"):
            return str(PurePosixPath(base) / PurePosixPath(source).name)
        return base
    message = f"{path!r} is under no source of {copy.text!r}"
    raise ValueError(message)


def covering_copies(image: ImageFile, path: str) -> tuple[ContextCopy, ...]:
    """Every context ``COPY``, in order, with a source that is ``path`` or an ancestor of it."""
    return tuple(
        copy for copy in image.copies if any(is_under(path, source) for source in copy.sources)
    )


def _segments(command: str) -> list[list[str]]:
    """The commands of one ``RUN``, split on ``&&`` and ``;``, each as an argv."""
    argvs: list[list[str]] = []
    for part in re.split(r"&&|;", command):
        if part.strip():
            argvs.append(shlex.split(part))
    return argvs


def install_targets(command: str, workdir: str) -> tuple[str, ...]:
    """The local directories a ``pip install`` in ``command`` installs, absolute.

    A requirement file (``-r``) or constraint (``-c``) argument is not a target, and neither
    is a flag. Only an argument that names a path (``.`` or one with a slash) counts.
    """
    targets: list[str] = []
    for argv in _segments(command):
        if "pip" not in argv or "install" not in argv:
            continue
        skip = False
        for token in argv[argv.index("install") + 1 :]:
            if skip:
                skip = False
            elif token in {"-r", "-c", "--requirement", "--constraint", "--python", "--target"}:
                skip = True
            elif not token.startswith("-") and (token == "." or "/" in token):
                targets.append(_absolute(workdir, token))
    return tuple(targets)


def project_install(image: ImageFile) -> Run:
    """The one ``RUN`` that installs the project (``.``), located by content."""
    found = [
        run for run in image.runs if image.workdir in install_targets(run.command, image.workdir)
    ]
    if len(found) != 1:
        message = f"expected exactly one RUN installing the project, found {len(found)}"
        raise ImageUnreadable(message)
    return found[0]


# --- the ignore file -----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Pattern:
    regex: re.Pattern[str]
    exclusion: bool


def _translate(pattern: str) -> re.Pattern[str]:
    out: list[str] = []
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if pattern.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
        elif pattern.startswith("**", index):
            out.append(".*")
            index += 2
        elif char == "*":
            out.append("[^/]*")
            index += 1
        elif char == "?":
            out.append("[^/]")
            index += 1
        elif char in "[]\\":
            message = f"an ignore pattern with {char!r} is not modelled: {pattern!r}"
            raise ImageUnreadable(message)
        else:
            out.append(re.escape(char))
            index += 1
    return re.compile("".join(out))


class IgnoreRules:
    """An ignore file read in the build tool's grammar."""

    def __init__(self, text: str) -> None:
        patterns: list[_Pattern] = []
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            exclusion = line.startswith("!")
            body = line[1:] if exclusion else line
            body = normalize(body.lstrip("/"))
            patterns.append(_Pattern(_translate(body), exclusion))
        self._patterns = tuple(patterns)

    def excludes(self, path: str) -> bool:
        """Whether the build context drops ``path``: a pattern on it or an ancestor, last wins."""
        target = normalize(path)
        parts = target.split("/")
        spellings = ["/".join(parts[: count + 1]) for count in range(len(parts))]
        excluded = False
        for pattern in self._patterns:
            if pattern.exclusion != excluded:
                continue
            if any(pattern.regex.fullmatch(spelling) for spelling in spellings):
                excluded = not pattern.exclusion
        return excluded


# --- what a Python module holds ---------------------------------------------------------------


def _inert(node: ast.stmt, *, first: bool) -> bool:
    """One statement of the inert-marker grammar: a docstring, a future import, an empty ``__all__``."""
    if first and isinstance(node, ast.Expr):
        return isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
    if isinstance(node, ast.ImportFrom):
        return node.module == "__future__" and node.level == 0
    if isinstance(node, ast.Assign | ast.AnnAssign):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        value = node.value
        return (
            len(targets) == 1
            and isinstance(targets[0], ast.Name)
            and targets[0].id == "__all__"
            and isinstance(value, ast.List | ast.Tuple)
            and not value.elts
        )
    return False


def has_code(source: str) -> bool:
    """Whether ``source`` goes beyond an inert package marker.

    Inert is exactly: an optional module docstring, ``from __future__ import ...`` and
    ``__all__`` bound to an empty list or tuple, annotated or not. Everything else is
    code, and so is a file that does not parse.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return True
    return any(not _inert(node, first=index == 0) for index, node in enumerate(tree.body))
