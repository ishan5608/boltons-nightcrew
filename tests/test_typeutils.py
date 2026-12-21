import copy
import pickle

import pytest

from boltons.typeutils import (make_sentinel, get_all_subclasses,
                               classproperty)
from boltons.typeutils import issubclass as safe_issubclass

NOT_SET = make_sentinel('not_set', var_name='NOT_SET')

def test_sentinel_falsiness():
    assert not NOT_SET


def test_sentinel_pickle():
    assert pickle.dumps(NOT_SET)

def test_sentinel_copy():
    test = make_sentinel('test')
    assert test is copy.copy(test)
    assert test is copy.deepcopy(test)


def test_get_all_subclasses_metaclass():
    class Meta(type):
        pass

    class SubMeta(Meta):
        pass

    assert get_all_subclasses(Meta) == [SubMeta]
    assert get_all_subclasses(SubMeta) == []


def test_sentinel_repr():
    assert repr(NOT_SET) == 'NOT_SET'
    assert repr(make_sentinel('test')) == "Sentinel('test')"
    assert repr(make_sentinel()) == "Sentinel('_MISSING')"


def test_sentinel_pickle_roundtrip():
    assert pickle.loads(pickle.dumps(NOT_SET)) is NOT_SET


def test_sentinel_var_name_outside_module():
    namespace = {'__name__': 'not_a_real_module',
                 'make_sentinel': make_sentinel}
    with pytest.raises(ValueError):
        exec("make_sentinel('x', var_name='X')", namespace)


def test_issubclass():
    assert safe_issubclass(bool, int)
    assert not safe_issubclass(int, bool)
    assert not safe_issubclass('hi', 'friend')
    assert not safe_issubclass(1, int)


def test_get_all_subclasses_diamond():
    class A:
        pass

    class B(A):
        pass

    class C(A):
        pass

    class D(B, C):
        pass

    assert get_all_subclasses(A) == [B, C, D]


def test_get_all_subclasses_non_type():
    with pytest.raises(TypeError):
        get_all_subclasses(object())


def test_classproperty():
    class Widget:
        kind = 'widget'

        @classproperty
        def label(cls):
            return cls.__name__ + ':' + cls.kind

    class Gadget(Widget):
        kind = 'gadget'

    assert Widget.label == 'Widget:widget'
    assert Gadget.label == 'Gadget:gadget'
    assert Gadget().label == 'Gadget:gadget'
