from pickle import loads, dumps
from types import SimpleNamespace

import pytest

from boltons import namedutils
from boltons.namedutils import namedlist, namedtuple

Point = namedtuple('Point', 'x, y', rename=True)
MutablePoint = namedlist('MutablePoint', 'x, y', rename=True)


def test_namedlist():
    p = MutablePoint(x=10, y=20)

    assert p == [10, 20]
    p[0] = 11
    assert p == [11, 20]
    p.x = 12
    assert p == [12, 20]


def test_namedlist_pickle():
    p = MutablePoint(x=10, y=20)
    assert p == loads(dumps(p))


def test_namedtuple_pickle():
    p = Point(x=10, y=20)
    assert p == loads(dumps(p))


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_empty_field_name_raises_value_error(factory):
    # `all()` is True for the empty string, so an empty name used to pass both
    # ValueError checks and reach `name[0].isdigit()`, raising IndexError.
    with pytest.raises(ValueError):
        factory('Point', ['x', ''])


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_empty_type_name_raises_value_error(factory):
    with pytest.raises(ValueError):
        factory('', ['x', 'y'])


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_invalid_character_still_raises_value_error(factory):
    with pytest.raises(ValueError):
        factory('Point', ['x', 'y-z'])


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_non_identifier_alnum_name(factory):
    # '²' passes str.isalnum() but is not valid in a Python identifier
    with pytest.raises(ValueError):
        factory('T', ['value\u00b2'])
    assert factory('T', ['value\u00b2', 'b'], rename=True)._fields == ('_0', 'b')


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
@pytest.mark.parametrize("typename, field_names, match", [
    ('class', ['x'], 'keyword'),
    ('Point', ['x', 'def'], 'keyword'),
    ('1Point', ['x'], 'number'),
    ('Point', ['x', '_y'], 'underscore'),
    ('Point', ['x', 'x'], 'duplicate'),
])
def test_invalid_names_raise_value_error(factory, typename, field_names, match):
    with pytest.raises(ValueError, match=match):
        factory(typename, field_names)


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_rename_replaces_invalid_fields(factory):
    cls = factory('T', ['a', 'def', 'a', '_b', '1c'], rename=True)
    assert cls._fields == ('a', '_1', '_2', '_3', '_4')


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_verbose_prints_class_definition(factory, capsys):
    factory('Point', 'x y', verbose=True)
    out = capsys.readouterr().out
    assert 'class Point(' in out
    assert "_fields = ('x', 'y')" in out


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_syntax_error_includes_class_definition(factory, monkeypatch):
    def bad_exec(*_args):
        raise SyntaxError('boom')

    monkeypatch.setattr(namedutils, 'exec', bad_exec, raising=False)
    with pytest.raises(SyntaxError, match='boom') as exc_info:
        factory('Point', 'x y')
    assert 'class Point(' in exc_info.value.msg


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_missing_getframe_skips_module_assignment(factory, monkeypatch):
    monkeypatch.setattr(namedutils, '_sys', SimpleNamespace())
    cls = factory('Point', 'x y')
    assert cls.__module__ == 'named%s_Point' % factory.__name__[5:]


@pytest.mark.parametrize("factory", [namedtuple, namedlist])
def test_generated_methods(factory):
    cls = factory('Point', 'x y')
    p = cls(1, 2)
    assert repr(p) == 'Point(x=1, y=2)'
    assert p._asdict() == {'x': 1, 'y': 2}
    assert p.__dict__ == {'x': 1, 'y': 2}
    assert p._replace(y=3) == cls(1, 3)
    assert cls._make([4, 5]) == cls(4, 5)
    with pytest.raises(TypeError):
        cls._make([1])
    with pytest.raises(ValueError):
        p._replace(z=1)
