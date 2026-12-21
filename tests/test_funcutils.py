import threading
import time

import pytest

from boltons.funcutils import (copy_function,
                               total_ordering,
                               format_invocation,
                               format_exp_repr,
                               format_nonexp_repr,
                               inspect_formatargspec,
                               get_module_callables,
                               mro_items,
                               dir_dict,
                               partial_ordering,
                               wraps,
                               FunctionBuilder,
                               InstancePartial,
                               CachedInstancePartial,
                               noop,
                               once)


class Greeter:
    def __init__(self, greeting):
        self.greeting = greeting

    def greet(self, excitement='.'):
        return self.greeting.capitalize() + excitement

    partial_greet = InstancePartial(greet, excitement='!')
    cached_partial_greet = CachedInstancePartial(greet, excitement='...')

    def native_greet(self):
        return self.greet(';')


class SubGreeter(Greeter):
    pass


def test_partials():
    g = SubGreeter('hello')

    assert g.greet() == 'Hello.'
    assert g.native_greet() == 'Hello;'
    assert g.partial_greet() == 'Hello!'
    assert g.cached_partial_greet() == 'Hello...'
    assert CachedInstancePartial(g.greet, excitement='s')() == 'Hellos'

    g.native_greet = 'native reassigned'
    assert g.native_greet == 'native reassigned'

    g.partial_greet = 'partial reassigned'
    assert g.partial_greet == 'partial reassigned'

    g.cached_partial_greet = 'cached_partial reassigned'
    assert g.cached_partial_greet == 'cached_partial reassigned'


def test_partial_descriptors():
    for name in ('partial_greet', 'cached_partial_greet'):
        partial_obj = Greeter.__dict__[name]
        assert partial_obj._partialmethod.func is Greeter.greet
    with pytest.raises(TypeError):
        Greeter.cached_partial_greet


def test_copy_function():
    def callee():
        return 1
    callee_copy = copy_function(callee)
    assert callee is not callee_copy
    assert callee() == callee_copy()


def test_total_ordering():
    @total_ordering
    class Number:
        def __init__(self, val):
            self.val = int(val)

        def __gt__(self, other):
            return self.val > other

        def __eq__(self, other):
            return self.val == other

    num = Number(3)
    assert num > 0
    assert num == 3

    assert num < 5
    assert num >= 2
    assert num != 1


def test_format_invocation():
    assert format_invocation('d') == "d()"
    assert format_invocation('f', ('a', 'b')) == "f('a', 'b')"
    assert format_invocation('g', (), {'x': 'y'})  == "g(x='y')"
    assert format_invocation('h', ('a', 'b'), {'x': 'y', 'z': 'zz'}) == "h('a', 'b', x='y', z='zz')"

def test_format_invocation_extras():
    kwarg_pairs = [('b', 2), ('a', 1)]
    assert format_invocation('f', kwargs=kwarg_pairs) == 'f(b=2, a=1)'
    assert format_invocation('f', (1,), repr=str) == 'f(1)'
    with pytest.raises(TypeError):
        format_invocation('f', bad=True)


class Flag:
    def __init__(self, length, width, depth=None):
        self.length = length
        self.width = width
        self.depth = depth


def test_format_exp_repr():
    flag = Flag(5, 10)
    assert format_exp_repr(flag, ['length', 'width'], [], ['depth']) == 'Flag(5, 10)'
    flag2 = Flag(5, 15, 2)
    res = format_exp_repr(flag2, ['length'], ['width', 'depth', 'width'])
    assert res == 'Flag(5, width=15, depth=2)'
    res = format_exp_repr(flag2, ['length'], opt_names=['depth'],
                          opt_key=lambda v: v == 2)
    assert res == 'Flag(5)'


def test_format_nonexp_repr():
    flag = Flag(5, 10)
    res = format_nonexp_repr(flag, ['length', 'width', 'length'], ['depth'])
    assert res == '<Flag length=5 width=10>'
    assert format_nonexp_repr(flag) == '<Flag id=%s>' % id(flag)
    res = format_nonexp_repr(flag, opt_names=['width'], opt_key=lambda v: v > 5)
    assert res == '<Flag id=%s>' % id(flag)


def test_inspect_formatargspec():
    res = inspect_formatargspec(['a', 'b'], varargs='args', varkw='kw',
                                defaults=(1,), kwonlyargs=['c'],
                                kwonlydefaults={'c': 2},
                                annotations={'a': int, 'return': str})
    assert res == '(a: int, b=1, *args, c=2, **kw) -> str'
    res = inspect_formatargspec(['a'], kwonlyargs=['k'], posonlyargs=['a'])
    assert res == '(a, /, *, k)'


class _OddAttrs:
    __name__ = 'fake_funcutils_mod'
    number = 1

    @property
    def broken(self):
        raise RuntimeError('unreadable')


def test_get_module_callables():
    mod = _OddAttrs()
    mod.Flag = type('Flag', (), {'__module__': mod.__name__})
    mod.func = noop
    types, funcs = get_module_callables(mod)
    assert types == {'Flag': mod.Flag}
    assert funcs == {}

    types, funcs = get_module_callables('boltons.funcutils',
                                        ignore=lambda n: n != 'noop')
    assert types == {}
    assert funcs == {'noop': noop}


def test_mro_items_and_dir_dict():
    assert ('length', None) not in list(mro_items(Flag))
    assert '__init__' in dict(mro_items(Flag))
    odd = _OddAttrs()
    assert dir_dict(odd)['number'] == 1
    assert 'broken' not in dir_dict(odd)
    with pytest.raises(RuntimeError):
        dir_dict(odd, raise_exc=True)


def test_partial_ordering():
    @partial_ordering
    class MySet(frozenset):
        def __le__(self, other):
            return self.issubset(other)

        def __ge__(self, other):
            return self.issuperset(other)

    a, b, c = MySet([1, 2, 3]), MySet([1, 2]), MySet([1, 2, 4])
    assert b < a and not b > a
    assert not a < c and not c > a


@pytest.mark.parametrize('expected', [1, [1], [(1, None)]])
def test_wraps_bad_expected(expected):
    with pytest.raises(ValueError):
        wraps(noop, expected=expected)(noop)


def test_function_builder_from_noncallable():
    with pytest.raises(TypeError):
        FunctionBuilder.from_func(1)


def test_noop():
    assert noop() is None
    assert noop(1, 2) is None
    assert noop(a=1, b=2) is None


def test_once_executes_only_once():
    call_count = 0

    @once
    def get_value():
        nonlocal call_count
        call_count += 1
        return 42

    assert get_value() == 42
    assert get_value() == 42
    assert get_value() == 42
    assert call_count == 1


def test_once_caches_result():
    @once
    def get_list():
        return [1, 2, 3]

    result1 = get_list()
    result2 = get_list()
    assert result1 is result2


def test_once_thread_safety():
    call_count = 0
    barrier = threading.Barrier(10)

    @once
    def slow_computation():
        nonlocal call_count
        call_count += 1
        time.sleep(0.5)
        return 99

    results = []
    errors = []

    def worker():
        try:
            barrier.wait()
            results.append(slow_computation())
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert call_count == 1
    assert all(r == 99 for r in results)
    assert len(results) == 10
