import builtins
import getpass
import importlib.util
import json
import os
import random
import runpy
import socket
import sys
import types

import pytest

from boltons import ecoutils


def test_basic():
    # basic sanity test
    prof = ecoutils.get_profile()

    assert prof['python']['bin'] == sys.executable


def test_scrub():
    prof = ecoutils.get_profile(scrub=True)

    assert prof['username'] == '-'
    assert prof['hostname'] == '-'
    assert prof['hostfqdn'] == '-'
    assert prof['cwd'] == '-'
    assert prof['uname']['node'] == '-'
    assert prof['python']['bin'] == '-'
    assert prof['python']['argv'] == '-'


def test_scrub_does_not_resolve_the_host(monkeypatch):
    def unreachable(*args):
        raise AssertionError('scrubbed profile resolved the host name')

    monkeypatch.setattr(socket, 'gethostname', unreachable)
    monkeypatch.setattr(socket, 'getfqdn', unreachable)

    prof = ecoutils.get_profile(scrub=True)

    assert prof['hostname'] == '-'
    assert prof['hostfqdn'] == '-'


def test_scrub_does_not_read_the_cwd(monkeypatch):
    calls = []
    real_getcwd = os.getcwd

    def recording_getcwd():
        calls.append('getcwd')
        return real_getcwd()

    monkeypatch.setattr(os, 'getcwd', recording_getcwd)

    prof = ecoutils.get_profile(scrub=True)

    assert calls == []

    assert prof['cwd'] == '-'


def test_unexpected_kwarg():
    with pytest.raises(TypeError):
        ecoutils.get_profile(bogus=True)


def test_username_failure(monkeypatch):
    def broken_getuser():
        raise KeyError('no user')

    monkeypatch.setattr(getpass, 'getuser', broken_getuser)

    assert ecoutils.get_profile()['username'] == ''


def test_profile_json():
    compact = ecoutils.get_profile_json()
    indented = ecoutils.get_profile_json(indent=True)

    assert '\n' not in compact
    assert '\n  "' in indented
    assert json.loads(compact)['_eco_version'] == ecoutils.ECO_VERSION
    assert json.loads(indented)['guid'] == json.loads(compact)['guid']


def test_main(capsys):
    ecoutils.main()

    out = capsys.readouterr().out
    assert json.loads(out)['_eco_version'] == ecoutils.ECO_VERSION


def test_escape_shell_args_sh():
    args = ['plain', '', 'has space', "it's"]
    expected = "plain '' 'has space' 'it'\"'\"'s'"

    assert ecoutils._escape_shell_args(args, style='sh') == expected


def test_escape_shell_args_cmd():
    args = ['plain', '', 'a b\\', 'x\\"y', 'c\\d']
    expected = 'plain "" "a b\\\\" x\\\\\\"y c\\d'

    assert ecoutils._escape_shell_args(args, style='cmd') == expected


def test_escape_shell_args_default_style(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'win32')
    assert ecoutils._escape_shell_args(['a b']) == '"a b"'

    monkeypatch.setattr(sys, 'platform', 'linux')
    assert ecoutils._escape_shell_args(['a b']) == "'a b'"


def test_escape_shell_args_bad_style():
    with pytest.raises(ValueError):
        ecoutils._escape_shell_args(['a'], style='bogus')


def _load_fresh_ecoutils(monkeypatch, blocked=()):
    """Execute ecoutils into a new module object, failing the imports
    named in *blocked*, without touching the cached boltons.ecoutils."""
    real_import = builtins.__import__

    def blocking_import(name, *args, **kwargs):
        if name in blocked:
            raise ImportError('blocked: ' + name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', blocking_import)
    spec = importlib.util.spec_from_file_location('_fresh_ecoutils',
                                                  ecoutils.__file__)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(builtins, '__import__', real_import)
    return mod


def test_fallbacks_when_optional_modules_missing(monkeypatch):
    def broken_system_random():
        raise NotImplementedError('no urandom')

    monkeypatch.setattr(random, 'SystemRandom', broken_system_random)
    monkeypatch.delattr(socket, 'has_ipv6')
    blocked = ('readline', 'sqlite3', 'ssl', 'tkinter', 'zlib',
               'xml.parsers', 'multiprocessing', 'threading', 'resource')

    mod = _load_fresh_ecoutils(monkeypatch, blocked)

    assert mod.HAVE_URANDOM is False
    assert mod.getrandbits is random.getrandbits
    assert mod.CPU_COUNT == 0
    assert (mod.RLIMIT_FDS_SOFT, mod.RLIMIT_FDS_HARD) == (0, 0)
    features = mod.get_python_info()['features']
    assert features == dict(features, openssl='', expat='', sqlite='',
                            tkinter='', zlib='', readline=False,
                            ipv6=False, threading=False, urandom=False)
    assert mod.get_profile()['cpu_count'] == 0


def test_openssl_version_fallback(monkeypatch):
    monkeypatch.setitem(sys.modules, 'ssl', types.ModuleType('ssl'))

    mod = _load_fresh_ecoutils(monkeypatch)

    assert mod.OPENSSL_VERSION == 'OpenSSL >0.8.0'


def test_run_as_script(capsys):
    runpy.run_path(ecoutils.__file__, run_name='__main__')

    out = capsys.readouterr().out
    assert json.loads(out)['_eco_version'] == ecoutils.ECO_VERSION
