import sys
import warnings
from types import ModuleType

import pytest

from boltons.deprutils import DeprecatableModule, deprecate_module_member


_MOD_NAME = '_boltons_test_deprutils_fake_mod'


@pytest.fixture
def fake_mod():
    mod = ModuleType(_MOD_NAME)
    mod.old_func = lambda: 'old'
    mod.new_func = lambda: 'new'
    sys.modules[_MOD_NAME] = mod
    yield mod
    sys.modules.pop(_MOD_NAME, None)


def _get_attr_with_warnings(obj, name):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        value = getattr(obj, name)
    return value, caught


def test_deprecatable_module_copies_module(fake_mod):
    dmod = DeprecatableModule(fake_mod)
    assert isinstance(dmod, ModuleType)
    assert dmod.__name__ == _MOD_NAME
    assert dmod.old_func() == 'old'
    assert dmod.new_func() == 'new'


def test_deprecatable_module_creates_empty_registry(fake_mod):
    assert not hasattr(fake_mod, '_deprecated_members')
    dmod = DeprecatableModule(fake_mod)
    raw_dict = object.__getattribute__(dmod, '__dict__')
    assert raw_dict['_deprecated_members'] == {}
    value, caught = _get_attr_with_warnings(dmod, 'new_func')
    assert value() == 'new'
    assert caught == []


def test_deprecatable_module_missing_attr(fake_mod):
    dmod = DeprecatableModule(fake_mod)
    with pytest.raises(AttributeError):
        dmod.does_not_exist


def test_deprecate_module_member_wraps_and_warns(fake_mod):
    deprecate_module_member(_MOD_NAME, 'old_func', 'old_func is deprecated')
    wrapped = sys.modules[_MOD_NAME]
    assert isinstance(wrapped, DeprecatableModule)
    assert wrapped is not fake_mod

    value, caught = _get_attr_with_warnings(wrapped, 'old_func')
    assert value() == 'old'
    assert len(caught) == 1
    assert issubclass(caught[0].category, DeprecationWarning)
    assert str(caught[0].message) == 'old_func is deprecated'
    assert caught[0].filename == __file__

    value, caught = _get_attr_with_warnings(wrapped, 'new_func')
    assert value() == 'new'
    assert caught == []


def test_deprecate_module_member_reuses_wrapper(fake_mod):
    deprecate_module_member(_MOD_NAME, 'old_func', 'old msg')
    wrapped = sys.modules[_MOD_NAME]
    deprecate_module_member(_MOD_NAME, 'new_func', 'new msg')
    assert sys.modules[_MOD_NAME] is wrapped
    assert wrapped._deprecated_members == {'old_func': 'old msg',
                                           'new_func': 'new msg'}

    _, caught = _get_attr_with_warnings(wrapped, 'new_func')
    assert [str(w.message) for w in caught] == ['new msg']
