import importlib
import pdb
import signal
import sys
from types import SimpleNamespace

import pytest

from boltons import debugutils
from boltons.debugutils import pdb_on_exception, pdb_on_signal, wrap_trace


@pytest.fixture
def restore_sigint():
    old_handler = signal.getsignal(signal.SIGINT)
    yield
    signal.signal(signal.SIGINT, old_handler)


def test_pdb_on_signal_default(monkeypatch, restore_sigint):
    calls = []
    monkeypatch.setattr(pdb, 'set_trace', lambda: calls.append('trace'))
    sentinel_handler = signal.default_int_handler
    signal.signal(signal.SIGINT, sentinel_handler)

    pdb_on_signal()
    handler = signal.getsignal(signal.SIGINT)
    assert handler is not sentinel_handler

    handler(signal.SIGINT, None)
    assert calls == ['trace']
    # the handler re-installs itself after the breakpoint
    assert signal.getsignal(signal.SIGINT) is not sentinel_handler


def test_pdb_on_signal_explicit(restore_sigint):
    pdb_on_signal(signal.SIGINT)
    assert callable(signal.getsignal(signal.SIGINT))


def test_pdb_on_exception(monkeypatch, capsys):
    post_mortems = []
    monkeypatch.setattr(pdb, 'post_mortem', post_mortems.append)
    monkeypatch.setattr(sys, 'excepthook', sys.__excepthook__)

    pdb_on_exception(limit=5)
    assert sys.excepthook is not sys.__excepthook__

    try:
        raise ValueError('oops')
    except ValueError:
        exc_type, exc_val, exc_tb = sys.exc_info()
    sys.excepthook(exc_type, exc_val, exc_tb)

    assert post_mortems == [exc_tb]
    assert 'test_pdb_on_exception' in capsys.readouterr().err


class Target:
    def __init__(self):
        self.value = 1

    def add(self, x, y=0):
        return x + y

    def boom(self):
        raise ValueError('boom')

    @property
    def broken(self):  # skipped by wrap_trace since access fails
        raise RuntimeError('unreadable')


def test_trace_print_hook_output(capsys):
    wrapped = wrap_trace(Target(), label='tgt')
    assert wrapped.add(1, y=2) == 3
    wrapped.value = 5
    del wrapped.value
    out = capsys.readouterr().out
    assert 'Target.add(1, y=2) -> 3' in out
    assert 'Target.value = 5' in out
    assert 'del' in out
    assert 'tgt' in out


def test_trace_raise_not_suppressed(capsys):
    wrapped = wrap_trace(Target())
    with pytest.raises(ValueError):
        wrapped.boom()
    assert 'raise' in capsys.readouterr().out


def test_trace_raise_event_disabled():
    events = []
    wrapped = wrap_trace(Target(), events=['call', 'return'],
                         hook=lambda **kw: events.append(kw['event']))
    with pytest.raises(ValueError):
        wrapped.boom()
    assert wrapped.add(2) == 2
    assert events == ['call', 'call', 'return']


def test_trace_which_list_and_callable():
    events = []

    def hook(event, label, obj, attr_name, *a, **kw):
        events.append((event, attr_name))

    wrapped = wrap_trace(Target(), hook=hook, which=['add'], events='call')
    wrapped.add(1)
    assert wrapped.boom.__name__ == 'boom'  # untraced method
    assert events == [('call', 'add')]

    del events[:]
    wrapped = wrap_trace(Target(), hook=hook, events='call',
                         which=lambda name, val: name == 'add')
    wrapped.add(1)
    assert events == [('call', 'add')]


def test_trace_which_invalid():
    with pytest.raises(TypeError):
        wrap_trace(Target(), which=42)


def test_copy_func_meta_tolerates_errors():
    class Strict:
        def __setattr__(self, name, value):
            if name == '__module__':
                raise AttributeError(name)
            object.__setattr__(self, name, value)

    wrapped = Strict()
    debugutils._copy_func_meta(wrapped, len)  # len has no __dict__
    assert wrapped.__name__ == 'len'


def test_new_traced_instance_failure():
    with pytest.raises(TypeError):
        debugutils._new_traced_instance(SimpleNamespace(__mro__=()), object())


def test_unset_fallback_without_typeutils(monkeypatch):
    # blocking typeutils forces the plain object() sentinel fallback
    monkeypatch.setitem(sys.modules, 'boltons.typeutils', None)
    try:
        importlib.reload(debugutils)
        assert type(debugutils._UNSET) is object
    finally:
        monkeypatch.undo()
        importlib.reload(debugutils)
    assert type(debugutils._UNSET) is not object


def test_trace_class_object_unsupported():
    # classes themselves cannot be instantiated as traced types
    with pytest.raises(TypeError):
        wrap_trace(Target, events='call', hook=lambda **kw: None)
