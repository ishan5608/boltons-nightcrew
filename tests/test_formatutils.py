import re
from collections import namedtuple

import pytest

from boltons.formatutils import (get_format_args,
                                 split_format_str,
                                 tokenize_format_str,
                                 infer_positional_format_args,
                                 construct_format_field_str,
                                 BaseFormatField,
                                 DeferredValue as DV)


PFAT = namedtuple("PositionalFormatArgTest", "fstr arg_vals res")

_PFATS = [PFAT('{} {} {}', ('hi', 'hello', 'bye'), "hi hello bye"),
          PFAT('{:d} {}', (1, 2), "1 2"),
          PFAT('{!s} {!r}', ('str', 'repr'), "str 'repr'"),
          PFAT('{[hi]}, {.__name__!r}', ({'hi': 'hi'}, re), "hi, 're'"),
          PFAT('{{joek}} ({} {})', ('so', 'funny'), "{joek} (so funny)")]


def test_pos_infer():
    for i, (tmpl, args, res) in enumerate(_PFATS):
        converted = infer_positional_format_args(tmpl)
        assert converted.format(*args) == res


_TEST_TMPLS = ["example 1: {hello}",
               "example 2: {hello:*10}",
               "example 3: {hello:*{width}}",
               "example 4: {hello!r:{fchar}{width}}, {width}, yes",
               "example 5: {0}, {1:d}, {2:f}, {1}",
               "example 6: {}, {}, {}, {1}"]


def test_get_fstr_args():
    results = []
    for t in _TEST_TMPLS:
        inferred_t = infer_positional_format_args(t)
        res = get_format_args(inferred_t)
        assert res


def test_split_fstr():
    results = []
    for t in _TEST_TMPLS:
        res = split_format_str(t)
        results.append(res)
        assert res


def test_tokenize_format_str():
    results = []
    for t in _TEST_TMPLS:
        res = tokenize_format_str(t)
        results.append(res)
        assert res


def test_tokenize_format_str_no_resolve_pos():
    tokens = tokenize_format_str('{}{x} end', resolve_pos=False)
    assert [str(t) for t in tokens] == ['{}', '{x}', ' end']
    assert tokens[0].fname == ''


def test_deferredvalue():
    def myfunc():
        myfunc.called += 1
        return 123

    myfunc.called = 0

    dv = DV(myfunc)
    assert str(dv) == '123'
    assert myfunc.called == 1
    assert str(dv) == '123'
    assert myfunc.called == 1
    dv.cache_value = False
    assert str(dv) == '123'
    assert myfunc.called == 2
    assert str(dv) == '123'
    assert myfunc.called == 3


def test_construct_format_field_str():
    assert construct_format_field_str(None, 'd', 'r') == ''
    assert construct_format_field_str('x', '', None) == '{x}'
    assert construct_format_field_str('x', '>10', 'r') == '{x!r:>10}'


@pytest.mark.parametrize('fstr', ['{a.b}', '{a[0]}', '{}'])
def test_get_format_args_invalid(fstr):
    with pytest.raises(ValueError):
        get_format_args(fstr)


def test_base_format_field():
    plain = BaseFormatField('name')
    assert repr(plain) == "BaseFormatField('name')"
    assert str(plain) == '{name}'
    assert not plain.is_positional

    specced = BaseFormatField('0', '>{width}d')
    assert repr(specced) == "BaseFormatField('0', '>{width}d')"
    assert specced.is_positional
    assert specced.subfields == ['width']
    assert specced.type_func is int

    converted = BaseFormatField('obj.attr', None, 'r')
    assert repr(converted) == "BaseFormatField('obj.attr', '', 'r')"
    assert str(converted) == '{obj.attr!r}'
    assert converted.base_name == 'obj'
    assert converted.subpath == ['attr']


def test_deferredvalue_conversions():
    dv = DV(lambda: '42')
    assert int(dv) == 42
    assert float(dv) == 42.0
    assert repr(dv) == "'42'"
    assert dv.__unicode__() == '42'
    assert format(dv, '>4') == '  42'
    # str value with an int presentation type falls back to conversion
    assert format(dv, 'd') == '42'
    assert '{0:.1f}'.format(DV(lambda: 3)) == '3.0'
