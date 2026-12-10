"""A schema is a closed set of declared types; anything else is refused, never accepted as free."""

from __future__ import annotations

from dataclasses import InitVar, dataclass, field
from typing import Annotated, Any

import pytest

from entropic_kernel.spec.declared import Scalar, Shape, Table, resolve
from entropic_kernel.spec.loader import load_spec
from entropic_kernel.spec.refusal import Reason, SpecRefusal

FILE = "schema.toml"


@dataclass(frozen=True, slots=True)
class Good:
    spec_version: int
    name: Annotated[str, Shape(r"[a-z]+")]
    flag: bool


@dataclass(frozen=True, slots=True)
class WithTable:
    spec_version: int
    inner: Good


@dataclass(frozen=True, slots=True)
class FloatField:
    spec_version: int
    ratio: float


@dataclass(frozen=True, slots=True)
class AnyField:
    spec_version: int
    anything: Any


@dataclass(frozen=True, slots=True)
class ObjectField:
    spec_version: int
    anything: object


@dataclass(frozen=True, slots=True)
class OptionalField:
    spec_version: int
    maybe: str | None


@dataclass(frozen=True, slots=True)
class BareListField:
    spec_version: int
    items: list  # type: ignore[type-arg]  # the unparametrized container is the test


@dataclass(frozen=True, slots=True)
class DefaultField:
    spec_version: int
    name: str = "x"


@dataclass(frozen=True, slots=True)
class FactoryField:
    spec_version: int
    name: str = field(default_factory=str)


@dataclass(frozen=True, slots=True)
class NoInitField:
    spec_version: int
    name: str = field(init=False, default="x")


@dataclass(slots=True)
class NotFrozen:
    spec_version: int


@dataclass(frozen=True)
class NotSlotted:
    spec_version: int


@dataclass(frozen=True, slots=True)
class ShapeOnInt:
    spec_version: int
    count: Annotated[int, Shape(r"[0-9]+")]


@dataclass(frozen=True, slots=True)
class SecondAnnotation:
    spec_version: int
    name: Annotated[str, Shape(r"[a-z]+"), "note"]


@dataclass(frozen=True, slots=True)
class BadPattern:
    spec_version: int
    name: Annotated[str, Shape(r"[a-")]


@dataclass(frozen=True, slots=True)
class InitOnlyField:
    spec_version: int
    token: InitVar[str]


@dataclass(frozen=True, slots=True)
class BareInitOnlyField:
    spec_version: int
    token: InitVar  # type: ignore[type-arg]  # the bare init-only declaration is the test


@dataclass(frozen=True, slots=True, init=False)
class NoConstructor:
    spec_version: int


@dataclass(frozen=True, slots=True)
class CustomConstructor:
    spec_version: int

    def __init__(self) -> None:
        """Kept by the dataclass decorator, which never replaces a constructor the class has."""


@dataclass(frozen=True, slots=True)
class NoVersion:
    name: str


@dataclass(frozen=True, slots=True)
class VersionIsStr:
    spec_version: str


@dataclass(frozen=True, slots=True)
class VersionIsBool:
    spec_version: bool


@dataclass(frozen=True, slots=True)
class VersionShaped:
    spec_version: Annotated[int, Shape(r"1")]


@dataclass(frozen=True, slots=True)
class Selfish:
    spec_version: int
    again: Selfish


@dataclass(frozen=True, slots=True)
class Unresolvable:
    spec_version: int
    name: NoSuchType  # noqa: F821 -- the unresolved name is the test


def refusal_of(schema: type) -> SpecRefusal:
    with pytest.raises(SpecRefusal) as raised:
        resolve(schema, file=FILE)
    return raised.value


def test_a_good_schema_resolves_to_its_tables_and_scalars_in_declaration_order() -> None:
    root = resolve(WithTable, file=FILE)
    assert [item.name for item in root.fields] == ["spec_version", "inner"]
    inner = root.fields[1]
    assert isinstance(inner, Table)
    assert [item.name for item in inner.fields] == ["spec_version", "name", "flag"]
    name = inner.fields[1]
    assert isinstance(name, Scalar)
    assert name.kind is str
    assert name.shape is not None
    assert name.shape.pattern == "[a-z]+"
    assert isinstance(inner.fields[2], Scalar)
    assert inner.fields[2].kind is bool


@pytest.mark.parametrize(
    ("schema", "path"),
    [
        pytest.param(FloatField, ("ratio",), id="float"),
        pytest.param(AnyField, ("anything",), id="any"),
        pytest.param(ObjectField, ("anything",), id="object"),
        pytest.param(OptionalField, ("maybe",), id="optional"),
        pytest.param(BareListField, ("items",), id="unparametrized-list"),
        pytest.param(DefaultField, ("name",), id="default"),
        pytest.param(FactoryField, ("name",), id="default-factory"),
        pytest.param(NoInitField, ("name",), id="not-in-init"),
        pytest.param(InitOnlyField, ("token",), id="init-only-variable"),
        pytest.param(BareInitOnlyField, ("token",), id="bare-init-only-variable"),
        pytest.param(NotFrozen, (), id="not-frozen"),
        pytest.param(NotSlotted, (), id="not-slotted"),
        pytest.param(NoConstructor, (), id="no-generated-constructor"),
        pytest.param(ShapeOnInt, ("count",), id="shape-on-an-int"),
        pytest.param(SecondAnnotation, ("name",), id="a-second-annotation"),
        pytest.param(BadPattern, ("name",), id="a-pattern-that-does-not-compile"),
        pytest.param(NoVersion, ("spec_version",), id="no-version"),
        pytest.param(VersionIsStr, ("spec_version",), id="version-is-a-string"),
        pytest.param(VersionIsBool, ("spec_version",), id="version-is-a-boolean"),
        pytest.param(VersionShaped, ("spec_version",), id="version-with-a-shape"),
        pytest.param(Selfish, ("again",), id="a-table-that-contains-itself"),
        pytest.param(Unresolvable, (), id="an-annotation-that-does-not-resolve"),
    ],
)
def test_an_unsupported_declaration_is_a_schema_refusal_and_never_accept_anything(
    schema: type, path: tuple[str, ...]
) -> None:
    refusal = refusal_of(schema)
    assert refusal.reason is Reason.SCHEMA
    assert refusal.key_path == path
    assert refusal.file == FILE


def test_a_class_that_is_not_a_dataclass_is_a_schema_refusal() -> None:
    refusal = refusal_of(dict)
    assert refusal.reason is Reason.SCHEMA


@pytest.mark.parametrize(
    "text",
    ["spec_version = 1\nanything = 1\n", 'spec_version = 1\nanything = "x"\n'],
    ids=["integer", "string"],
)
def test_a_schema_refusal_comes_before_any_text_is_read(text: str) -> None:
    with pytest.raises(SpecRefusal) as raised:
        load_spec(text, AnyField, file=FILE, versions=(1,))
    assert raised.value.reason is Reason.SCHEMA
    assert raised.value.key_path == ("anything",)


@pytest.mark.parametrize("schema", [InitOnlyField, BareInitOnlyField], ids=["typed", "bare"])
def test_an_init_only_variable_is_refused_as_a_schema_and_never_as_a_type_error(
    schema: type,
) -> None:
    """``dataclasses.fields`` never lists an ``InitVar``, yet the constructor requires it.

    MEASURED 2026-12-10 (Python 3.12.15, CodeRabbit local review): a root with ``spec_version: int``
    and ``token: InitVar[str]`` resolved, and the build then raised ``TypeError: S.__init__()
    missing 1 required positional argument: 'token'``, a second exception type for a spec file.
    """
    with pytest.raises(SpecRefusal) as raised:
        load_spec("spec_version = 1\n", schema, file=FILE, versions=(1,))
    assert (raised.value.key_path, raised.value.reason) == (("token",), Reason.SCHEMA)
    assert raised.value.file == FILE


def test_a_schema_with_no_generated_constructor_is_refused_as_a_schema_and_never_as_a_type_error() -> (
    None
):
    """``init=False`` leaves ``__init__`` to ``object``, which takes no arguments.

    MEASURED 2026-12-10 (Python 3.12.15, CodeRabbit local review, loop 2): a frozen, slotted root
    with ``spec_version: int`` and ``init=False`` resolved, and the build then raised
    ``TypeError: S() takes no arguments``. Each field still reads ``init=True``: the flag on the
    class and the flag on the field are separate settings.
    """
    with pytest.raises(SpecRefusal) as raised:
        load_spec("spec_version = 1\n", NoConstructor, file=FILE, versions=(1,))
    assert (raised.value.key_path, raised.value.reason) == ((), Reason.SCHEMA)
    assert raised.value.file == FILE


def test_a_constructor_that_does_not_take_the_declared_fields_is_a_schema_refusal() -> None:
    """The one place the loader runs schema code is the call that builds the value.

    MEASURED 2026-12-10 (Python 3.12.15, CodeRabbit local review, loop 3): with ``init=True`` a
    class body that defines ``__init__`` keeps it, and the flag proves nothing about it. A
    constructor that takes no ``spec_version`` raised ``TypeError`` from the build. The refusal
    keeps the original fault as its cause.
    """
    with pytest.raises(SpecRefusal) as raised:
        load_spec("spec_version = 1\n", CustomConstructor, file=FILE, versions=(1,))
    assert (raised.value.key_path, raised.value.reason) == ((), Reason.SCHEMA)
    assert raised.value.file == FILE
    assert isinstance(raised.value.__cause__, TypeError)


def test_a_good_schema_still_loads_beside_the_refused_ones() -> None:
    value = load_spec(
        'spec_version = 1\nname = "x"\nflag = false\n', Good, file=FILE, versions=(1,)
    )
    assert value == Good(1, "x", False)
