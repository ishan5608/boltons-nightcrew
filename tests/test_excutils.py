import sys

import pytest

from boltons import excutils
from boltons.excutils import ExceptionCauseMixin


class MyErr(ExceptionCauseMixin, Exception):
    pass


@pytest.fixture
def short_trace(monkeypatch):
    # keep extracted stacks inside this file; some runner frames have no
    # source line, which _DeferredLine cannot render
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)


def _wrap_in_handler(*args):
    try:
        raise ValueError('inner')
    except ValueError as ve:
        return MyErr(ve, *args)


def test_cause_str_outside_handler():
    err = MyErr(ValueError('inner'))
    assert 'ValueError: inner' in str(err)


def test_no_cause():
    err = MyErr('plain message')
    assert err.cause is None
    assert str(err) == 'plain message'
    assert err._get_message() == 'plain message'


def test_outside_handler_formatting():
    err = MyErr(ValueError('inner'))
    assert not hasattr(err, 'full_trace')
    assert err.root_cause is err.cause
    assert str(err) == ' caused by ValueError: inner'

    err = MyErr(ValueError('inner'), 'msg')
    assert str(err) == 'msg (caused by ValueError: inner)'
    assert err.get_str() == 'MyErr: msg (caused by ValueError: inner)'


def test_wrap_in_handler(short_trace):
    err = _wrap_in_handler('outer msg')
    assert isinstance(err.cause, ValueError)
    assert err.full_trace
    assert err.full_trace[-1].name == '_wrap_in_handler'
    text = str(err)
    assert text.startswith('outer msg --- Wrapped traceback')
    assert text.endswith('MyErr: outer msg (caused by ValueError: inner)')
    full = err.get_str()
    assert full.startswith('Traceback (most recent call last):\n')
    assert "raise ValueError('inner')" in full


def test_wrap_in_handler_no_message(short_trace):
    err = _wrap_in_handler()
    text = str(err)
    assert text.startswith('Wrapped traceback (most recent call last):\n')
    assert text.endswith('MyErr:  caused by ValueError: inner')


def test_nested_wrap_copies_trace():
    inner = _wrap_in_handler('inner wrap')
    outer = MyErr(inner, 'outer wrap')
    assert outer.cause is inner
    assert outer.root_cause is inner.root_cause
    assert outer.full_trace == inner.full_trace
    assert outer.full_trace is not inner.full_trace
    assert outer._tb == inner._tb
    assert outer._stack == inner._stack


def test_cause_unrelated_to_current_exception():
    try:
        raise KeyError('current')
    except KeyError:
        err = MyErr(ValueError('other'), 'msg')
    assert not hasattr(err, 'full_trace')
    assert str(err) == 'msg (caused by ValueError: other)'


def test_module_example(short_trace):
    with pytest.raises(excutils.MathError) as exc_info:
        excutils.main()
    err = exc_info.value
    assert isinstance(err.cause, excutils.MathError)
    assert isinstance(err.root_cause, ZeroDivisionError)
    assert 'whoops_math' in [item.name for item in err.full_trace]
    assert 'hi (caused by ZeroDivisionError: division by zero)' in str(err)


def test_deferred_line():
    lineno = test_deferred_line.__code__.co_firstlineno
    expected = 'def test_deferred_line():'
    line = excutils._DeferredLine(__file__, lineno, globals())
    same = excutils._DeferredLine(__file__, lineno)
    other = excutils._DeferredLine(__file__, lineno + 1)
    assert set(line.module_globals) == {'__name__', '__loader__'}
    assert line == same
    assert line != other
    assert not line != same
    assert str(line) == expected
    assert str(line) == expected  # cached
    assert repr(line) == repr(expected)
    assert len(line) == len(expected)
    assert line.strip() == expected

    missing = excutils._DeferredLine('/nonexistent/file.py', 1)
    assert missing.__str__() is None


def test_extract_from_frame():
    items = excutils._extract_from_frame()
    assert items[-1].name == 'test_extract_from_frame'
    assert repr(items[-1]).endswith(' <%r>' % items[-1].frame_id)
    assert len(excutils._extract_from_frame(limit=1)) == 1
