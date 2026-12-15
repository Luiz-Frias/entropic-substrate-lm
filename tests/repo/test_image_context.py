"""The image build context, tied to the source attestation table and the member table.

The pod worker judges its own image against the commit: ``verify_source_tree`` compares
every file under each attested prefix with the committed bytes and refuses a prefix that
holds none. The image holds only what its ``Containerfile`` copies from the build context,
and the project install parses the workspace table before it resolves anything. A member
directory the context lacks fails that parse (Amendment 1 of the workspace-members brief,
plan row D38), and a prefix the context lacks makes the pod refuse its own image. So the
three lists must agree, and none of them may be restated here.

Everything is read from the files that define it: the attestation table from its one
statement (``SOURCE_ATTESTATION`` in the bootstrap script, not from the package copy that
a sibling test pins equal), the copy list from ``Containerfile``, the members from
``scripts/member_table.py`` and the ignore rules from ``.containerignore``. The one literal
is ``PAYLOAD_EXCEPTIONS``: context copies that are not source and therefore not attested.
It is compared by set equality, so an exception that is no longer copied is red too.

The build tool is not run (no image is built under the freeze, plan rulings R12 and R25).
The matcher that reads the ignore file carries controls on the real file instead.
"""

from __future__ import annotations

import ast
import os
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from pathlib import PurePosixPath

import member_table
import pytest

import image_context as ctx
import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT

# A context copy that is not source, so no prefix attests it. Compared by set equality
# against what the copy list actually holds beyond attested sources.
PAYLOAD_EXCEPTIONS: Mapping[str, str] = {
    "models/field-pphi-v1.pt": (
        "a DVC payload (2.5 MB frozen-field weights baked into the image so credential-free "
        "pods can load them); git tracks only its .dvc pointer, so the attested source tree "
        "never lists it"
    ),
}


def _tracked() -> list[str]:
    return ctx.tracked_files(REPO_ROOT)


def attested_prefixes() -> tuple[str, ...]:
    """The prefixes of the one ``SOURCE_ATTESTATION`` statement, read by AST from its file."""
    tree = ast.parse((REPO_ROOT / "scripts/h_probe_bootstrap.py").read_text(encoding="utf-8"))
    tables = [
        node.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "SOURCE_ATTESTATION"
        and node.value is not None
    ]
    assert len(tables) == 1, "the bootstrap script must hold exactly one SOURCE_ATTESTATION"
    rows: tuple[tuple[str, tuple[str, ...]], ...] = ast.literal_eval(tables[0])
    return tuple(prefix for prefix, _ in rows)


def _image(text: str | None = None) -> ctx.ImageFile:
    return ctx.parse_containerfile(
        text if text is not None else (REPO_ROOT / "Containerfile").read_text(encoding="utf-8")
    )


def _rules(text: str | None = None) -> ctx.IgnoreRules:
    return ctx.IgnoreRules(
        text if text is not None else (REPO_ROOT / ".containerignore").read_text(encoding="utf-8")
    )


# --- the four tie rows, as pure functions of their inputs -------------------------------------


def copy_problems(
    image: ctx.ImageFile, prefixes: Iterable[str], tracked: Sequence[str]
) -> list[str]:
    """Every attested prefix is copied before the project install, to the same path under WORKDIR."""
    install = ctx.project_install(image)
    problems: list[str] = []
    for prefix in prefixes:
        copies = ctx.covering_copies(image, prefix)
        if not copies:
            problems.append(f"attested prefix {prefix!r} lies under no context COPY")
        for copy in copies:
            if copy.order > install.order:
                problems.append(f"attested prefix {prefix!r} is copied after the project install")
            expected = str(PurePosixPath(image.workdir) / prefix)
            actual = ctx.landing(copy, prefix, tracked)
            if actual != expected:
                problems.append(
                    f"attested prefix {prefix!r} lands at {actual!r}, where the pod reads {expected!r}"
                )
    return problems


def unexplained_sources(
    image: ctx.ImageFile, prefixes: Iterable[str], tracked: Sequence[str]
) -> list[str]:
    """Context COPY sources that are neither an attested prefix nor wholly covered by attested ones."""
    attested = tuple(prefixes)
    unexplained: set[str] = set()
    for copy in image.copies:
        for source in copy.sources:
            if source in attested:
                continue
            covered = [prefix for prefix in attested if ctx.is_under(prefix, source)]
            below = [name for name in tracked if ctx.is_under(name, source)]
            if (
                covered
                and below
                and all(any(ctx.is_under(name, prefix) for prefix in covered) for name in below)
            ):
                continue
            unexplained.add(source)
    return sorted(unexplained)


def member_projects(members: Sequence[member_table.Member]) -> list[str]:
    """Each member's project file, derived from its source root the way the scope guard does."""
    return [
        ctx.normalize(str(PurePosixPath(member_table.member_dir(member)) / "pyproject.toml"))
        for member in members
    ]


def member_problems(
    image: ctx.ImageFile,
    prefixes: Sequence[str],
    tracked: Sequence[str],
    members: Sequence[member_table.Member],
) -> list[str]:
    """Every member directory and project file lies under a copied, attested prefix."""
    copied = [prefix for prefix in prefixes if not copy_problems(image, [prefix], tracked)]
    problems: list[str] = []
    wanted = [*member_table.package_dirs(members=members), *member_projects(members)]
    for path in wanted:
        if not any(ctx.is_under(path, prefix) for prefix in copied):
            problems.append(f"{path!r} lies under no copied, attested prefix")
    return problems


def ignored_under(
    rules: ctx.IgnoreRules, prefixes: Iterable[str], tracked: Sequence[str]
) -> list[str]:
    """Tracked files under an attested prefix that the ignore file drops from the context."""
    attested = tuple(prefixes)
    return [
        name
        for name in tracked
        if any(ctx.is_under(name, prefix) for prefix in attested) and rules.excludes(name)
    ]


def dist_name(project_file: str) -> str:
    """The distribution a project file declares, spelled as setuptools names its egg-info."""
    with (REPO_ROOT / project_file).open("rb") as handle:
        name = tomllib.load(handle)["project"]["name"]
    assert isinstance(name, str)
    return name.replace("-", "_")


def build_residue(
    members: Sequence[member_table.Member], prefixes: Sequence[str]
) -> list[tuple[str, str]]:
    """``(member, path)`` of the editable-install metadata each member's source root would hold.

    Only members whose source root lies under an attested prefix: the pod reads nothing else.
    """
    return [
        (member.name, f"{member.source_root}/{dist_name(project)}.egg-info/PKG-INFO")
        for member, project in zip(members, member_projects(members), strict=True)
        if any(ctx.is_under(member.source_root, prefix) for prefix in prefixes)
    ]


# --- the rows on the real files ----------------------------------------------------------------


def test_every_attested_prefix_is_copied_before_the_install_to_the_path_the_pod_reads() -> None:
    assert copy_problems(_image(), attested_prefixes(), _tracked()) == []


def test_every_context_copy_is_attested_or_a_named_payload_exception() -> None:
    unexplained = unexplained_sources(_image(), attested_prefixes(), _tracked())
    assert unexplained == sorted(PAYLOAD_EXCEPTIONS), (
        "a context COPY beyond the attested prefixes (or an exception no longer copied): "
        f"{unexplained!r} against {sorted(PAYLOAD_EXCEPTIONS)!r}"
    )


def test_every_member_directory_lies_under_a_copied_attested_prefix() -> None:
    assert member_problems(_image(), attested_prefixes(), _tracked(), member_table.MEMBERS) == []


def test_the_ignore_file_drops_nothing_the_pod_attests() -> None:
    assert ignored_under(_rules(), attested_prefixes(), _tracked()) == []


def test_the_ignore_file_drops_each_members_editable_install_metadata() -> None:
    """An untracked ``<dist>.egg-info`` under a member would make the pod refuse its own image.

    MEASURED 2026-12-09 (conductor, `[M]`): every synced checkout holds 28 untracked files, four
    under each member's ``<dist>.egg-info``; ``.gitignore`` drops them from git and ``.containerignore``
    did not drop them from the context. Judged on synthetic paths, since they are untracked.
    """
    residue = build_residue(member_table.MEMBERS, attested_prefixes())
    assert len(residue) == len(member_table.MEMBERS) - 1, "every member but the residue is judged"
    rules = _rules()
    assert [name for name, path in residue if not rules.excludes(path)] == []


def test_the_dockerignore_path_is_still_the_symlink_to_the_containerignore() -> None:
    link = REPO_ROOT / ".dockerignore"
    assert link.is_symlink() and os.readlink(link) == ".containerignore"


# --- the rows have teeth: each fails on the break it guards ------------------------------------


def _containerfile() -> str:
    return (REPO_ROOT / "Containerfile").read_text(encoding="utf-8")


_COPY_LINE = "COPY packages/ ./packages/\n"


def test_deleting_the_packages_copy_is_named_by_the_prefix_row_and_the_member_row() -> None:
    assert _COPY_LINE in _containerfile()
    image = _image(_containerfile().replace(_COPY_LINE, ""))
    prefixes, tracked = attested_prefixes(), _tracked()
    assert any("'packages'" in problem for problem in copy_problems(image, prefixes, tracked))
    assert member_problems(image, prefixes, tracked, member_table.MEMBERS) != []


def test_a_copy_below_the_project_install_is_named() -> None:
    install = "RUN /bin/uv pip install --system --no-cache --no-deps .\n"
    assert install in _containerfile()
    moved = _containerfile().replace(_COPY_LINE, "").replace(install, install + _COPY_LINE)
    problems = copy_problems(_image(moved), attested_prefixes(), _tracked())
    assert problems == ["attested prefix 'packages' is copied after the project install"]


def test_a_second_unattested_copy_is_named() -> None:
    extra = _containerfile().replace(_COPY_LINE, _COPY_LINE + "COPY docs/ ./docs/\n")
    unexplained = unexplained_sources(_image(extra), attested_prefixes(), _tracked())
    assert unexplained == sorted({"docs", *PAYLOAD_EXCEPTIONS})


def test_an_exception_that_is_no_longer_copied_is_a_difference() -> None:
    no_payload = "\n".join(
        line for line in _containerfile().splitlines() if "field-pphi-v1.pt" not in line
    )
    unexplained = unexplained_sources(_image(no_payload), attested_prefixes(), _tracked())
    assert unexplained == [] and unexplained != sorted(PAYLOAD_EXCEPTIONS)


def test_a_prefix_that_lands_elsewhere_is_named() -> None:
    elsewhere = _containerfile().replace("COPY configs/ ./configs/", "COPY configs/ ./cfg/")
    problems = copy_problems(_image(elsewhere), attested_prefixes(), _tracked())
    assert problems == [
        "attested prefix 'configs' lands at '/app/cfg', where the pod reads '/app/configs'"
    ]


def test_a_partial_copy_of_an_attested_directory_is_not_attested() -> None:
    partial = _containerfile().replace(
        _COPY_LINE, _COPY_LINE + "COPY packages/entropic-kernel/ ./k/\n"
    )
    unexplained = unexplained_sources(_image(partial), attested_prefixes(), _tracked())
    assert "packages/entropic-kernel" in unexplained


def test_a_covering_directory_must_hold_nothing_but_attested_files() -> None:
    tracked = [*_tracked(), "src/stray.txt"]
    assert "src" in unexplained_sources(_image(), attested_prefixes(), tracked)


def test_adding_packages_to_the_ignore_file_is_named() -> None:
    rules = _rules((REPO_ROOT / ".containerignore").read_text(encoding="utf-8") + "packages/\n")
    dropped = ignored_under(rules, attested_prefixes(), _tracked())
    assert dropped
    assert all(name.startswith("packages/") for name in dropped)


def test_a_missing_egg_info_line_is_named_for_every_member() -> None:
    text = (REPO_ROOT / ".containerignore").read_text(encoding="utf-8")
    assert "**/*.egg-info\n" in text
    rules = _rules(text.replace("**/*.egg-info\n", ""))
    residue = build_residue(member_table.MEMBERS, attested_prefixes())
    assert sorted(name for name, path in residue if not rules.excludes(path)) == sorted(
        name for name, _ in residue
    )


def test_a_member_outside_every_attested_prefix_is_named() -> None:
    stranger = member_table.Member(
        name="stranger",
        source_root="elsewhere/stranger/src",
        import_roots=("stranger",),
        tests_root="elsewhere/stranger/tests",
        kinds=("unit",),
    )
    problems = member_problems(
        _image(), attested_prefixes(), _tracked(), (*member_table.MEMBERS, stranger)
    )
    assert problems == [
        "'elsewhere/stranger/src/stranger' lies under no copied, attested prefix",
        "'elsewhere/stranger/pyproject.toml' lies under no copied, attested prefix",
    ]


# --- the reader refuses what it does not model --------------------------------------------------


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("FROM b\nADD src/ ./src/\n", "ADD"),
        ("FROM b\nCOPY <<EOF /x\nbody\nEOF\n", "heredoc"),
        ('FROM b\nCOPY ["src", "/app"]\n', "JSON-array"),
        ("FROM b\nCOPY --chown=1:1 src/ ./src/\n", "flag"),
        ("FROM b\nCOPY src/*.py ./src/\n", "glob"),
        ("FROM b\nCOPY . .\n", "glob, root"),
        ("FROM b\nFROM c\n", "build stage"),
        ("FROM b\nFROBNICATE x\n", "does not know"),
        ("FROM b\nWORKDIR /app\nENV PYTHONPATH=$X/src\n", "substituted"),
        ("FROM b\nCOPY a b c\n", "slash"),
    ],
)
def test_the_reader_refuses_an_unmodelled_construct_by_name(text: str, named: str) -> None:
    with pytest.raises(ctx.ImageUnreadable, match=named):
        ctx.parse_containerfile(text)


def test_a_copy_from_another_image_is_not_a_context_copy() -> None:
    image = ctx.parse_containerfile("FROM b\nCOPY --from=x /uv /bin/\nCOPY src/ ./src/\n")
    assert [copy.sources for copy in image.copies] == [("src",)]


def test_the_install_is_located_by_content_and_must_be_exactly_one() -> None:
    export = "RUN /bin/uv export --frozen && /bin/uv pip install --system -r /tmp/r.txt\n"
    install = "RUN /bin/uv pip install --system --no-deps .\n"
    one = ctx.parse_containerfile(f"FROM b\nWORKDIR /app\n{export}{install}")
    assert ctx.project_install(one).order == 3
    for text in (f"FROM b\nWORKDIR /app\n{export}", f"FROM b\nWORKDIR /app\n{install}{install}"):
        with pytest.raises(ctx.ImageUnreadable, match="exactly one RUN installing the project"):
            ctx.project_install(ctx.parse_containerfile(text))


def test_continuations_and_interleaved_comments_are_joined() -> None:
    image = ctx.parse_containerfile(
        "FROM b\nWORKDIR /app\nRUN a \\\n  # note\n  && /bin/uv pip install --no-deps .\n"
    )
    assert ctx.install_targets(image.runs[0].command, image.workdir) == ("/app",)


# --- the ignore matcher has teeth of its own, on the real file --------------------------------


def test_a_bare_pattern_is_anchored_but_a_doubled_star_reaches_any_depth() -> None:
    """The file's own MEASURED comment: a bare ``.venv`` excludes only the top-level one."""
    assert not ctx.IgnoreRules(".venv\n").excludes("agent/worktrees/x/.venv/lib/a.py")
    assert ctx.IgnoreRules(".venv\n").excludes(".venv/lib/a.py")
    assert ctx.IgnoreRules("**/.venv\n").excludes("agent/worktrees/x/.venv/lib/a.py")
    real = _rules()
    assert real.excludes(".claude/worktrees/x/.venv/lib/a.py")


def test_a_negation_re_includes_and_the_last_match_wins() -> None:
    real = _rules()
    assert real.excludes("models/x")
    assert not real.excludes("models/field-pphi-v1.pt")
    rules = ctx.IgnoreRules("a/\n!a/keep\na/keep/drop\n")
    assert rules.excludes("a/x") and not rules.excludes("a/keep")
    assert rules.excludes("a/keep/drop")


def test_a_star_stops_at_a_slash_and_a_doubled_star_does_not() -> None:
    rules = ctx.IgnoreRules("*.pyc\n")
    assert rules.excludes("a.pyc") and not rules.excludes("d/a.pyc")
    assert ctx.IgnoreRules("**/*.pyc\n").excludes("d/e/a.pyc")
    assert ctx.IgnoreRules("**/*.egg-info\n").excludes("a/b.egg-info/PKG-INFO")


@pytest.mark.parametrize("line", ["a[bc]\n", "a\\ b\n"])
def test_an_ignore_syntax_the_matcher_does_not_model_fails_loudly(line: str) -> None:
    with pytest.raises(ctx.ImageUnreadable, match="not modelled"):
        ctx.IgnoreRules(line)


def test_the_real_ignore_file_is_inside_the_modelled_grammar() -> None:
    assert _rules().excludes(".env")
