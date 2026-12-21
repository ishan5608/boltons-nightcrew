import json
import sys
from io import StringIO

import pytest

from boltons.tbutils import (TracebackInfo,
                             ExceptionInfo,
                             Callpoint,
                             print_exception,
                             fix_print_exception,
                             format_exception_only,
                             ContextualCallpoint,
                             ContextualExceptionInfo,
                             ParsedException,
                             _DeferredLine)


class _CustomError(Exception):
    pass


class _Unprintable:
    def __repr__(self):
        raise RuntimeError('no repr')

    def __str__(self):
        raise RuntimeError('no str')



def test_exception_info():
    # test ExceptionInfo and TracebackInfo and hooks, via StringIOs
    builtin_exc_hook = sys.excepthook
    fix_print_exception()
    tbi_str = ''

    def test():
        raise ValueError('yay fun')

    fake_stderr1 = StringIO()
    fake_stderr2 = StringIO()
    sys.stderr = fake_stderr1

    try:
        test()
    except:
        exc, _, exc_traceback = sys.exc_info()
        tbi = TracebackInfo.from_traceback(exc_traceback)
        exc_info = ExceptionInfo.from_exc_info(*sys.exc_info())
        exc_info2 = ExceptionInfo.from_current()
        tbi_str = str(tbi)
        print_exception(*sys.exc_info(), file=fake_stderr2)
        new_exc_hook_res = fake_stderr2.getvalue()
        builtin_exc_hook(*sys.exc_info())
        builtin_exc_hook_res = fake_stderr1.getvalue()
    finally:
        sys.stderr = sys.__stderr__

    # Single frame
    single_frame_str = tbi.frames[-1].tb_frame_str()
    assert 'in test' in single_frame_str
    assert 'yay fun' in single_frame_str

    # Traceback info
    assert len(tbi_str.splitlines()) == 5
    assert 'yay fun' in tbi_str

    # Full except hook output
    assert 'ValueError: yay fun' in new_exc_hook_res
    assert "ValueError('yay fun')" in new_exc_hook_res
    assert len(new_exc_hook_res) > len(tbi_str)

    if sys.version_info <= (3, 12):
        # output diverges with Python 3.13+, see https://github.com/mahmoud/boltons/issues/365
        # TLDR tbutils only has minimal handling for anchors (e.g., ~~~~^^)
        assert new_exc_hook_res == builtin_exc_hook_res


def test_contextual():
    def func1():
        return func2()
    def func2():
        x = 5
        return func3()
    def func3():
        return ContextualCallpoint.from_current(level=2)

    callpoint = func1()
    assert callpoint.func_name == 'func2'
    line = str(callpoint.line)
    assert line.startswith(' ')
    assert line.strip() == 'return func3()'
    assert 'func2' in repr(callpoint)

    try:
        json.dumps(callpoint.to_dict())
    except TypeError:
        raise AssertionError("to_dict result is not JSON serializable")

    def func_a():
        a = 1
        raise Exception('func_a exception')
    def func_b():
        b = 2
        return func_a()
    def func_c():
        c = 3
        return func_b()

    try:
        func_c()
    except Exception as e:
        ctx_ei = ContextualExceptionInfo.from_current()
        ctx_ei_str = ctx_ei.get_formatted()

    ctx_ei_lines = ctx_ei_str.splitlines()
    assert ctx_ei_lines[-1] == 'Exception: func_a exception'
    assert ctx_ei_lines[0] == 'Traceback (most recent call last):'
    assert len(ctx_ei_lines) == 10
    assert "Exception('func_a exception')" in ctx_ei_str
    assert ctx_ei.tb_info.frames[2].local_reprs['b'] == '2'


def test_callpoint_empty_repr_and_deferred_line_eq():
    assert repr(Callpoint(None, None, None, None, None)).startswith('<')
    dl1 = _DeferredLine(__file__, 1)
    assert dl1 == _DeferredLine(__file__, 1)
    assert dl1 != _DeferredLine(__file__, 2)
    assert str(dl1) == 'import json'
    assert repr(dl1) == repr('import json')
    assert len(dl1) == len('import json')
    assert Callpoint.__new__(Callpoint).to_dict() == {}


def test_traceback_info_from_frame():
    tbi = TracebackInfo.from_frame()
    assert tbi.frames[-1].func_name == 'test_traceback_info_from_frame'
    assert len(TracebackInfo.from_frame(limit=2)) == 2
    assert len(list(iter(tbi))) == len(tbi)
    assert repr(tbi).startswith('<TracebackInfo frames=')
    assert 'last=' in repr(tbi)
    assert repr(TracebackInfo([])) == '<TracebackInfo frames=0>'

    tbi_dict = tbi.to_dict()
    assert len(tbi_dict['frames']) == len(tbi)
    assert TracebackInfo.from_dict(tbi_dict).frames == tbi_dict['frames']


def test_traceback_info_no_exception():
    with pytest.raises(ValueError):
        TracebackInfo.from_traceback()


def test_exception_info_custom_type():
    try:
        raise _CustomError('custom msg')
    except _CustomError:
        exc_info = ExceptionInfo.from_current()

    assert exc_info.exc_type.endswith('._CustomError')
    assert exc_info.exc_type != '_CustomError'
    assert exc_info.get_formatted_exception_only() == (
        exc_info.exc_type + ': custom msg')
    exc_dict = exc_info.to_dict()
    assert exc_dict['exc_msg'] == 'custom msg'
    assert exc_dict['exc_tb'] == exc_info.tb_info.to_dict()
    json.dumps(exc_dict)

    exc_repr = repr(exc_info)
    assert exc_repr.startswith('<ExceptionInfo [')
    assert '(1 frames, last=' in exc_repr

    no_tb_repr = repr(ExceptionInfo('ValueError', 'oops', None))
    assert no_tb_repr == '<ExceptionInfo [ValueError: oops] (0 frames)>'


def test_contextual_callpoint_unprintable_and_trimming():
    cp = ContextualCallpoint('mod', 'mod.py', 'func', 10, 0,
                             pre_lines=['', 'before'],
                             post_lines=['after', ''])
    cp._populate_local_reprs({'bad': _Unprintable(), 'good': 1})
    assert cp.local_reprs == {'bad': '<unprintable _Unprintable object>',
                              'good': '1'}

    cp_dict = cp.to_dict()
    assert cp_dict['pre_lines'] == [{'lineno': 9, 'line': 'before'}]
    assert cp_dict['post_lines'] == [{'lineno': 10, 'line': 'after'}]


def test_format_exception_only():
    assert format_exception_only(None, None) == ['None\n']
    assert format_exception_only(ValueError, ValueError('')) == ['ValueError\n']
    assert format_exception_only(ValueError, _Unprintable()) == [
        'ValueError: <unprintable _Unprintable object>\n']

    custom_lines = format_exception_only(_CustomError, _CustomError('x'))
    assert len(custom_lines) == 1
    assert custom_lines[0].endswith('._CustomError: x\n')

    syn_err = SyntaxError('bad syntax', ('fake.py', 3, 4, 'x = = 1\n'))
    syn_lines = format_exception_only(SyntaxError, syn_err)
    assert syn_lines[0] == '  File "fake.py", line 3\n'
    assert syn_lines[1] == '    x = = 1\n'
    assert syn_lines[2].endswith('^\n')
    assert syn_lines[-1] == 'SyntaxError: bad syntax\n'

    bare_syn_lines = format_exception_only(SyntaxError, SyntaxError())
    assert bare_syn_lines[0] == '  File "<string>", line None\n'
    assert bare_syn_lines[-1] == 'SyntaxError: <no detail available>\n'


def test_print_exception_default_file():
    fake_stderr = StringIO()
    sys.stderr = fake_stderr
    try:
        print_exception(ValueError, ValueError('no tb'), None)
    finally:
        sys.stderr = sys.__stderr__
    assert fake_stderr.getvalue() == 'ValueError: no tb\n'


def test_parsed_exception_edge_cases():
    empty = ParsedException('ValueError', 'oops')
    assert empty.source_file is None
    assert empty.to_dict() == {'exc_type': 'ValueError',
                               'exc_msg': 'oops', 'frames': []}

    with pytest.raises(ValueError):
        ParsedException.from_string('not a traceback')

    truncated = ParsedException.from_string(
        b'Traceback (most recent call last):\n'
        b'  File "a.py", line 1, in f\n'
        b'Exception ignored in: <function f>\n'
        b'Exception ignored')
    assert truncated.source_file == 'a.py'
    assert truncated.frames[0]['source_line'] == ''

    syn_parsed = ParsedException.from_string(
        '  File "x.py", line 1\n'
        '    x = = 1\n'
        '      ^\n'
        'SyntaxError: invalid syntax')
    assert syn_parsed.exc_type == 'SyntaxError'
    assert syn_parsed.exc_msg == 'invalid syntax'
    assert syn_parsed.frames[0]['filepath'] == 'x.py'
    assert syn_parsed.frames[0]['source_line'] == 'x = = 1'


def test_deferred_line_keyerror(monkeypatch):
    def _raise_keyerror(*a, **kw):
        raise KeyError('missing')

    monkeypatch.setattr('linecache.getline', _raise_keyerror)
    dl = _DeferredLine(__file__, 1)
    assert str(dl) == ''
    assert len(dl) == 0


def test_parsed_exception_frame_is_last_line():
    parsed = ParsedException.from_string(
        'Traceback (most recent call last):\n'
        '  File "a.py", line 7, in f')
    assert parsed.frames == [{'filepath': 'a.py', 'lineno': '7',
                              'funcname': 'f', 'source_line': ''}]
    assert parsed.exc_type == ''
    assert parsed.exc_msg == ''
    assert parsed.to_string() == (
        'Traceback (most recent call last):\n'
        '  File "a.py", line 7, in f\n')


def test_parsed_exception_to_string_round_trip():
    tb_text = ('Traceback (most recent call last):\n'
               '  File "a.py", line 2, in f\n'
               '    return g(x)\n'
               '           ^^^^\n'
               '  File "b.py", line 5, in g\n'
               '    raise ValueError\n'
               'ValueError')
    parsed = ParsedException.from_string(tb_text)
    assert parsed.frames[0]['source_line_anchor'] == '       ^^^^'
    assert parsed.exc_msg == ''
    assert parsed.to_string() == tb_text
    assert repr(parsed).startswith("ParsedException('ValueError', ''")
