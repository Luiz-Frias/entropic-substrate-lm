"""The tree a move started from, read from git.

``rewrite_path_refs`` reads one tree and one mapping. That is not enough for one
shape (FOR-1815): after ``pkg.py`` moves to ``pkg/new.py``, the text ``pkg.new`` is
the module's attribute if it was written before the move and the destination if it
was written after, byte for byte the same. Only one of the two can be shown from a
repository: that a FILE was there, as it is now, before the move. This module reads
what that takes, for one moved file and one swept file:

* ``started``: the PRE-MOVE TREE, the parent of the one commit that introduced the
  new path, with the moved file as that tree holds it. A revision is taken only
  when it holds the old path and not the new one. The new path's whole history is
  read, merges included: a move made, reverted on a side branch and made again
  introduces the path twice, and then no one tree is "before" it. A move that is
  not committed has no tree yet: HEAD would do until someone swept, committed what
  the sweep wrote and then committed the move, and from then on the tree before the
  move holds the sweep's own output (MEASURED 2026-12-02). The tree is found from
  history and never taken from an argument, because ``--git-renames BASE HEAD`` may
  name a ``BASE`` many commits before the move.
* ``copy``: the swept file as that tree holds it. ``holds``: whether it holds a path.

What a tree holds is read from the TREE, never from the objects this clone has at
hand: a clone made without its old blobs, or a path that held a submodule link,
answers that the object is missing where the tree lists the path (MEASURED
2026-12-03: a module that stood there was then taken for absent and a name rewritten).
A file the tree lists and the clone cannot produce is a ``NoClock``, and so is a
symbolic link: git holds a link as its target's path, which is not the file's text.
The tree is listed once and its files are read through one git process, so the files a
sweep reads start git no more often. Finding the tree is another matter: git is started
three times for every commit that touched the destination (MEASURED 2026-12-03: 610
processes for 200 such commits; FOR-1833).

Nothing here says a line was written AFTER the move, and nothing can: commit order
is not writing order. MEASURED 2026-12-02 on a first cut that trusted it: a line
written before the move on another branch and rebased or squashed onto it is
committed after it, and was left stale with exit 0.

Every doubt is a ``NoClock`` with its reason: no checkout, a root below the top of
one, a shallow clone (its history may end before an earlier introduction), no one
tree from before the move, a tree that holds the swept file at two paths or in bytes
that do not decode.

Standard library only.
"""

from __future__ import annotations

import os
import stat
import subprocess  # nosec B404 -- fixed git argv, no shell
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Protocol

FILE_MODES = frozenset({"100644", "100755"})  # a regular file, as a tree lists it

# Where git looks instead of at the directory it runs in, or how far up from it. A hook
# exports these, and the checkout to read is the one at the root the sweep was given.
# MEASURED 2026-12-04 at ``f5df6898``, Codex on pull request 483 (FOR-1854): with a ceiling
# naming a bare repository kept in the tree, git asked in a folder of it found none.
_ELSEWHERE = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_CEILING_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_DIR",
        "GIT_INDEX_FILE",
        "GIT_NAMESPACE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PREFIX",
        "GIT_WORK_TREE",
    }
)
# A partial clone fetches a blob it lacks the moment it is asked for (MEASURED 2026-12-02:
# a dry run in a `--filter=blob:none` clone ran `git fetch` and doubled its pack files).
# A sweep reads; what the clone does not hold is no tree. And it reads each object as the
# commit holds it: `git replace` makes this checkout answer for one object with another
# (MEASURED 2026-12-03: an old copy replaced by today's file read as "unchanged since
# before the move", and `pkg.new` written after it was rewritten).
_READ_ONLY = {"GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"}
SHORT = 12  # characters of a revision shown in a report


@dataclass(frozen=True)
class Started:
    """The tree a move started from, and the moved file as that tree holds it."""

    revision: str
    source: bytes


@dataclass(frozen=True)
class NoClock:
    """No tree shows what stood before the move; ``reason`` says why."""

    reason: str


class Clock(Protocol):
    """Reads the tree a move started from."""

    def started(self, moved: tuple[str, str]) -> Started | NoClock:
        """The tree before ``moved``, an ``(old path, new path)`` pair, was made."""
        ...

    def copy(self, revision: str, relative: str, former: Sequence[str]) -> str | NoClock | None:
        """The swept file ``relative`` as ``revision`` holds it, looked for at the paths the
        mapping says it came from (``former``) and at its own. None when the tree does
        not hold it: a file added, renamed or never tracked since."""
        ...

    def holds(self, revision: str, path: str) -> bool:
        """Whether ``revision`` holds a file or a folder at ``path``."""
        ...


@dataclass
class GitClock:
    """The clock read from the git checkout whose top is ``root``. ``close`` it when done."""

    root: Path
    _starts: dict[tuple[str, str], Started | NoClock] = field(
        default_factory=dict[tuple[str, str], "Started | NoClock"]
    )
    _listings: dict[str, dict[str, tuple[str, str]]] = field(
        default_factory=dict[str, dict[str, tuple[str, str]]]
    )
    _reader: subprocess.Popen[bytes] | None = None

    def started(self, moved: tuple[str, str]) -> Started | NoClock:
        if moved not in self._starts:
            self._starts[moved] = self._start(*moved)
        return self._starts[moved]

    def copy(self, revision: str, relative: str, former: Sequence[str]) -> str | NoClock | None:
        listing = self._listing(revision)
        held = [path for path in dict.fromkeys([*former, relative]) if path in listing]
        if len(held) > 1:
            return NoClock(f"{revision[:SHORT]} holds it at more than one path ({', '.join(held)})")
        if not held:
            return None
        blob = self._file(revision, held[0])
        if isinstance(blob, NoClock):
            return blob
        try:
            return blob.decode("utf-8")
        except UnicodeDecodeError:
            return NoClock(f"{held[0]} does not decode as UTF-8 in {revision[:SHORT]}")

    def holds(self, revision: str, path: str) -> bool:
        """Whether the tree lists a file at ``path`` or anything beneath it."""
        listing = self._listing(revision)
        return path in listing or any(name.startswith(f"{path}/") for name in listing)

    def inside_git_directory(self) -> bool:
        """Git's own answer at the root, read with the variables a hook exports set aside.

        Only a plain ``false``, or git finding no repository at all, is a "no". Anything
        else is read on the safe side, as metadata: MEASURED 2026-12-03 at ``a35f3a89``,
        where every non-answer was a "no", a root of ``.git`` was swept under
        ``safe.bareRepository=explicit``, under a dubious-ownership refusal, and with a
        trace printed on stdout above the ``true``. The refusal is told from "no
        repository" by git's own English, hence ``LC_ALL``, and by how the FIRST line it
        prints begins: a refusal quotes the path it refuses, which may hold those very
        words, and a line break before them (MEASURED 2026-12-04 at ``f5df6898``,
        CodeRabbit on pull request 483, FOR-1855, where any line counted: such a path was
        swept; and with ``GIT_TRACE2`` on stderr a trace of the refusal quotes the path
        above git's own ``fatal:`` line). So a trace printed ahead of a "no repository"
        leaves it unread, and nothing below a ``HEAD`` is swept while one is on.
        """
        try:
            done = subprocess.run(  # nosec B603 B607 -- git from PATH by design; argv, no shell
                ["git", "rev-parse", "--is-inside-git-dir"],
                cwd=self.root,
                env={**self._env(), "LC_ALL": "C"},
                check=False,
                capture_output=True,
            )
        except OSError:  # no git on PATH: nobody to ask about a folder a HEAD stands over
            return True
        if done.returncode == 0:
            return done.stdout.strip() != b"false"
        return not done.stderr.startswith(b"fatal: not a git repository")

    def close(self) -> None:
        if self._reader is not None:
            self._reader.kill()
            self._reader.wait()
            self._reader = None

    def _start(self, old: str, new: str) -> Started | NoClock:
        if self._out("rev-parse", "--show-prefix") != "":
            return NoClock("the root swept is not the top of a git checkout")
        if self._out("rev-parse", "--is-shallow-repository") != "false":
            # Its history ends at a boundary, and an earlier introduction may lie beyond
            # it (MEASURED 2026-12-03: a move made, reverted and made again read as
            # introduced once at `--depth 2`, and a name written between was rewritten).
            return NoClock(
                "the checkout is shallow: its history may end before an earlier "
                f"introduction of {new}"
            )
        head = self._out("rev-parse", "--verify", "--quiet", "HEAD^{commit}")
        if not head:
            return NoClock("the checkout has no commit")
        trees = self._before_each_introduction(head, new)
        if isinstance(trees, NoClock):
            return trees
        if not self._lists(head, new):
            return NoClock(
                f"{new} is not in HEAD: the move is not committed, and until it is no "
                "tree is the one before it"
            )
        if len(trees) != 1:
            return NoClock(
                f"{new} was introduced {len(trees)} times in history: no one tree is before it"
            )
        tree = trees[0]
        if old not in self._listing(tree):
            return NoClock(f"{tree[:SHORT]}, the tree before {new}, does not hold {old}")
        source = self._file(tree, old)
        return source if isinstance(source, NoClock) else Started(tree, source)

    def _before_each_introduction(self, head: str, new: str) -> list[str] | NoClock:
        """The parent of every commit that put a file at ``new`` where no parent held one.

        A file: a folder or a link that stood at the path is not the destination, and
        the commit that put it there is not the move (MEASURED 2026-12-03 on a cut that
        took any entry: a folder named ``new.py`` made its own commit "the move", and
        the tree before it was two commits too old).

        ``--full-history``: by default git follows one side of a merge that left the
        path as that side had it, and a move made and reverted on the other side is
        never listed (MEASURED 2026-12-02: the second move then looked like the first).
        Each commit is checked by its exact path, so a pathspec git also reads as a
        pattern only lengthens the list.
        """
        trees: list[str] = []
        for commit in (self._out("rev-list", "--full-history", head, "--", new) or "").split():
            parents = (self._out("rev-list", "--parents", "-n", "1", commit) or "").split()[1:]
            if not self._lists(commit, new) or any(self._lists(p, new) for p in parents):
                continue
            if len(parents) != 1:
                return NoClock(
                    f"{new} first appears in {commit[:SHORT]}, a commit with {len(parents)} "
                    "parents: no one tree is before it"
                )
            trees.append(parents[0])
        return trees

    def _lists(self, revision: str, path: str) -> bool:
        """Whether one revision's tree holds a regular file at ``path``: asked of many
        revisions, so it lists the one path and not the tree."""
        done = self._git("ls-tree", "-z", revision, "--", path)
        entries = done.stdout.decode("utf-8", "surrogateescape").split("\0")
        return not done.returncode and any(
            entry.split(" ", 1)[0] in FILE_MODES for entry in entries
        )

    def _listing(self, revision: str) -> dict[str, tuple[str, str]]:
        """Every path one tree lists, with its mode and object: listed once, asked of often."""
        if revision not in self._listings:
            done = self._git("ls-tree", "-r", "-z", "--full-tree", revision)
            listing: dict[str, tuple[str, str]] = {}
            for entry in done.stdout.decode("utf-8", "surrogateescape").split("\0"):
                meta, tab, path = entry.partition("\t")
                if tab and not done.returncode:
                    mode, _kind, name = meta.split(" ")
                    listing[path] = (mode, name)
            self._listings[revision] = listing
        return self._listings[revision]

    def _file(self, revision: str, path: str) -> bytes | NoClock:
        """A regular file's bytes as the tree lists it, or why they cannot be had."""
        mode, name = self._listing(revision)[path]
        where = f"{path} in {revision[:SHORT]}"
        if mode not in FILE_MODES:
            return NoClock(f"{where} is not a regular file (mode {mode})")
        try:
            reader = self._reader = self._reader or subprocess.Popen(  # nosec B603 B607 -- as _git
                ["git", "cat-file", "--batch"],
                cwd=self.root,
                env=self._env(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            pipe_in, pipe_out = _pipes(reader)
            pipe_in.write(f"{name}\n".encode())
            pipe_in.flush()
            header = pipe_out.readline().split()
            if len(header) != 3 or header[1] != b"blob":  # "<name> missing": a partial clone
                return NoClock(f"{where} is listed, and this clone does not hold it")
            body = pipe_out.read(int(header[2]) + 1)
        except (OSError, ValueError):
            self.close()
            return NoClock(f"{where} could not be read from git")
        return body[:-1]

    def _out(self, *args: str) -> str | None:
        """The command's output without its trailing newline, or None when it failed."""
        done = self._git(*args)
        return None if done.returncode else done.stdout.decode("utf-8", "replace").strip()

    def _env(self) -> dict[str, str]:
        env = {name: value for name, value in os.environ.items() if name not in _ELSEWHERE}
        env.update(_READ_ONLY)
        return env

    def _git(self, *args: str) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(  # nosec B603 B607 -- git from PATH by design; argv, no shell
                ["git", *args], cwd=self.root, env=self._env(), check=False, capture_output=True
            )
        except OSError:  # no git on PATH, or the root is not a directory: no clock
            return subprocess.CompletedProcess(["git", *args], 127, b"", b"")


def inside_git_directory(folder: Path) -> bool:
    """True when git, asked at ``folder``, places it inside a git directory (FOR-1837).

    Git is asked, never imitated. MEASURED 2026-12-03 on a cut that read a git directory
    from its ``HEAD``, ``objects`` and ``refs`` entries, by an independent review: the
    folder a crashed ``git init`` leaves inside ``.git`` read as a work tree where git
    reads metadata, a folder holding a ``HEAD`` that says ``hello`` read as a git
    directory where git finds no repository, and a ``.git`` that cannot be searched raised
    PermissionError where ``1adcfc7b`` swept the tree beside it. It is asked only when a
    folder at or above ``folder`` holds a ``HEAD`` git would read one from, a file or a
    link, which every git directory does, so a sweep of an ordinary tree starts no process
    for this. MEASURED at ``a35f3a89``, where any entry of that name counted: a FIFO named
    ``HEAD`` above an ordinary tree hung the sweep, since git opens what it finds. The
    folders climbed are those above where ``folder`` really is, as git climbs them.
    MEASURED at ``c2511068``, CodeRabbit on pull request 483, where the spelled ones were
    climbed: under a link into the depths of a bare repository no ``HEAD`` was met, git
    was never asked, and a file there was rewritten.
    """
    real = above = os.path.realpath(folder)
    while not _holds_head(above):
        parent = os.path.dirname(above)
        if parent == above:
            return False
        above = parent
    if _would_block_git(real):  # no answer can be had: the safe side, as for a refusal
        return True
    return GitClock(folder).inside_git_directory()


_HEADS = ("HEAD", os.path.join(".git", "HEAD"))
_POINTER = b"gitdir: "  # how the one line of a `.git` file begins (gitrepository-layout)
_POINTER_READ = 1 << 16  # far past any path a kernel opens


def _would_block_git(folder: str) -> bool:
    """True when git, started at ``folder``, would open something that never answers.

    On its way up git opens the ``HEAD`` of every folder and of every ``.git`` in one, to
    see whether a git directory stands there, and a FIFO or a device of that name blocks
    the open for ever. MEASURED 2026-12-03 at ``d0bbb416``, Codex on pull request 483: a
    file named ``HEAD`` above and a FIFO of that name in the folder swept hung the sweep,
    with no repository anywhere. A link is only read as a link, and a folder fails at once.

    Where ``.git`` is a FILE git goes no further up: it follows the pointer or refuses, and
    opens no ``HEAD`` beside the file or above it (MEASURED 2026-12-04, git 2.56.0). So the
    climb ends there, on the ``HEAD`` the file points at. MEASURED the same day at
    ``f5df6898``, CodeRabbit on pull request 483, where the climb went on to the top and
    the pointer was not read: a FIFO named ``HEAD`` above a bare clone had the clone's
    linked worktree read as metadata (FOR-1857), and a ``.git`` file naming a folder whose
    ``HEAD`` is a FIFO hung the sweep (FOR-1856).

    Known limits. Only a ``HEAD`` is looked at: a FIFO named ``commondir`` or ``config`` in
    a git directory blocks git as well and is not seen here (MEASURED 2026-12-04, git
    2.56.0: the sweep of a folder in such a bare repository hung; FOR-1888). And the climb
    does not end at a real repository whose ``.git`` is a folder, since telling one would
    be imitating git, so a FIFO named ``HEAD`` above a checkout still has a folder of it,
    below a file of that name, read as metadata where git answers ``false`` (MEASURED the
    same day; FOR-1889).
    """
    while True:
        pointed = _pointer_blocks(folder)
        if pointed is not None:
            return pointed
        if any(_blocks(os.path.join(folder, held)) for held in _HEADS):
            return True
        parent = os.path.dirname(folder)
        if parent == folder:
            return False
        folder = parent


def _pointer_blocks(folder: str) -> bool | None:
    """Whether the ``HEAD`` a ``.git`` FILE in ``folder`` points at would block git; None
    where no such file can be read.

    The line is read as git reads it: a path from the folder unless it is a full one, the
    line ending of either system left off, the file found through a link (MEASURED
    2026-12-04, git 2.56.0: with CRLF, a full path, no line ending, or the file behind a
    link, a pointer at a bare repository is followed, the path taken from the folder that
    holds the link). A file that is no pointer is not told apart: what it says is taken as
    a path all the same. Git refuses such a file without opening a ``HEAD``, and a refusal
    is read as metadata, so the sweep is answered alike either way.
    """
    pointer = os.path.join(folder, ".git")
    try:
        if not stat.S_ISREG(os.stat(pointer).st_mode):
            return None
        with open(pointer, "rb") as held:
            said = held.read(_POINTER_READ)
    except (OSError, ValueError):
        return None
    named = os.fsdecode(said.removeprefix(_POINTER).rstrip(b"\r\n"))
    return _blocks(os.path.join(folder, named, "HEAD"))


def _blocks(path: str) -> bool:
    """True when opening ``path`` never returns: a FIFO or a device. Links are not followed."""
    try:
        mode = os.lstat(path).st_mode
    except (OSError, ValueError):
        return False
    return stat.S_ISFIFO(mode) or stat.S_ISCHR(mode) or stat.S_ISBLK(mode)


def _holds_head(folder: str) -> bool:
    try:
        mode = os.lstat(os.path.join(folder, "HEAD")).st_mode
    except (OSError, ValueError):
        return False
    return stat.S_ISREG(mode) or stat.S_ISLNK(mode)


def _pipes(reader: subprocess.Popen[bytes]) -> tuple[IO[bytes], IO[bytes]]:
    if reader.stdin is None or reader.stdout is None:  # opened with both: keeps the types honest
        message = "git cat-file --batch was started without its pipes"
        raise OSError(message)
    return reader.stdin, reader.stdout
