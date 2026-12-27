import errno
import importlib.util
import os.path
import pathlib
import sys
import types

import pytest



from boltons import fileutils
from boltons.fileutils import FilePerms, iter_find_files
from boltons.strutils import removeprefix


BOLTONS_PATH = os.path.dirname(os.path.abspath(fileutils.__file__))


def test_fileperms():
    up = FilePerms()
    up.other = ''
    up.user = 'xrw'
    up.group = 'rrrwx'
    try:
        up.other = 'nope'
    except ValueError:
        # correctly raised ValueError on invalid chars
        pass

    assert repr(up) == "FilePerms(user='rwx', group='rwx', other='')"
    assert up.user == 'rwx'
    assert oct(int(up)) == '0o770'

    assert int(FilePerms()) == 0


def test_fileperms_from_int_leading_zero_groups():
    assert int(FilePerms.from_int(0o007)) == 0o007
    assert FilePerms.from_int(0o070).group == 'rwx'
    assert FilePerms.from_int(0o070).user == ''


def test_fileperms_revoke():
    fp = FilePerms(user='rw', other='r')
    fp.other = ''
    assert int(fp) == 0o600
    fp.user = 'r'
    assert int(fp) == 0o400


class _FlushFailingFile:
    def __init__(self, f):
        self.f = f

    def write(self, data):
        return self.f.write(data)

    def fileno(self):
        return self.f.fileno()

    def flush(self):
        raise OSError('simulated flush failure')

    def close(self):
        self.f.close()


class _FlushFailingSaver(fileutils.AtomicSaver):
    def _open_part_file(self):
        super()._open_part_file()
        self.real_part_file = self.part_file
        self.part_file = _FlushFailingFile(self.real_part_file)


def test_atomicsaver_flush_failure_cleans_up(tmp_path):
    dest = tmp_path / 'output.bin'
    saver = _FlushFailingSaver(str(dest))
    try:
        with saver as f:
            f.write(b'data')
    except OSError as e:
        assert 'simulated flush failure' in str(e)
    else:
        raise AssertionError('expected OSError from flush')
    assert saver.real_part_file.closed
    assert not os.path.exists(saver.part_path)
    assert not dest.exists()



def test_atomicsaver_pathlike(tmp_path):
    dest = tmp_path / 'output.bin'
    with fileutils.AtomicSaver(dest) as f:
        f.write(b'pathlike works')
    assert dest.read_bytes() == b'pathlike works'


def test_iter_find_files_pathlike():
    boltons_path = pathlib.Path(BOLTONS_PATH)
    results = list(iter_find_files(boltons_path, patterns=['*.py']))
    basenames = [os.path.basename(p) for p in results]
    assert 'fileutils.py' in basenames


def test_iter_find_files():
    def _to_baseless_list(paths):
        return [removeprefix(p, BOLTONS_PATH).lstrip(os.path.sep) for p in paths]

    assert 'fileutils.py' in _to_baseless_list(iter_find_files(BOLTONS_PATH, patterns=['*.py']))

    boltons_parent = os.path.dirname(BOLTONS_PATH)
    assert 'fileutils.py' in _to_baseless_list(iter_find_files(boltons_parent, patterns=['*.py']))
    assert 'fileutils.py' not in _to_baseless_list(iter_find_files(boltons_parent, patterns=['*.py'], max_depth=0))


def test_iter_find_files_trailing_sep(tmp_path):
    sub2 = tmp_path / 'sub' / 'sub2'
    sub2.mkdir(parents=True)
    for path in (tmp_path / 'a.txt', tmp_path / 'sub' / 'b.txt', sub2 / 'c.txt'):
        path.write_text('x')

    def _names(directory):
        return sorted(os.path.basename(p) for p in
                      iter_find_files(directory, '*.txt', max_depth=1))

    assert _names(str(tmp_path)) == ['a.txt', 'b.txt']
    assert _names(str(tmp_path) + os.path.sep) == ['a.txt', 'b.txt']


def test_rotate_file_no_rotation(tmp_path):
    file_path = tmp_path / 'test_file.txt'
    fileutils.rotate_file(file_path)
    assert not file_path.exists()


def test_rotate_file_one_rotation(tmp_path):
    file_path = tmp_path / 'test_file.txt'
    file_path.write_text('test content')
    assert file_path.exists()

    fileutils.rotate_file(file_path)
    assert not file_path.exists()
    assert (tmp_path / 'test_file.1.txt').exists()


def test_rotate_file_full_rotation(tmp_path):
    file_path = tmp_path / 'test_file.txt'
    file_path.write_text('test content 0')
    for i in range(1, 6):
        cur_path = tmp_path / f'test_file.{i}.txt'
        cur_path.write_text(f'test content {i}')
        assert cur_path.exists()

    fileutils.rotate_file(file_path, keep=5)
    assert not file_path.exists()

    for i in range(1, 6):
        cur_path = tmp_path / f'test_file.{i}.txt'
        assert cur_path.read_text() == f'test content {i-1}'

    assert not (tmp_path / 'test_file.6.txt').exists()

def test_rotate_file_full_rotation_no_ext(tmp_path):
    file_path = tmp_path / 'test_file'
    file_path.write_text('test content 0')
    for i in range(1, 6):
        cur_path = tmp_path / f'test_file.{i}'
        cur_path.write_text(f'test content {i}')
        assert cur_path.exists()

    fileutils.rotate_file(file_path, keep=5)
    assert not file_path.exists()

    for i in range(1, 6):
        cur_path = tmp_path / f'test_file.{i}'
        assert cur_path.read_text() == f'test content {i-1}'

    assert not (tmp_path / 'test_file.6').exists()


def test_rotate_file_keep_one(tmp_path):
    # keep=1 used to delete the backup it had just made
    file_path = tmp_path / 'log.txt'
    for gen in range(3):
        file_path.write_text(f'gen {gen}')
        fileutils.rotate_file(file_path, keep=1)
        assert sorted(p.name for p in tmp_path.iterdir()) == ['log.1.txt']
        assert (tmp_path / 'log.1.txt').read_text() == f'gen {gen}'


def test_rotate_file_invalid_args(tmp_path):
    with pytest.raises(ValueError):
        fileutils.rotate_file(tmp_path / 'x.txt', keep=0)
    with pytest.raises(ValueError):
        fileutils.rotate_file(tmp_path)


def test_mkdir_p(tmp_path):
    target = str(tmp_path / 'a' / 'b')
    fileutils.mkdir_p(target)
    fileutils.mkdir_p(target)  # existing dir is fine
    assert os.path.isdir(target)
    file_path = tmp_path / 'f'
    file_path.write_text('x')
    with pytest.raises(OSError):
        fileutils.mkdir_p(str(file_path))


def test_fileperms_from_path(tmp_path):
    file_path = tmp_path / 'f'
    file_path.write_text('x')
    os.chmod(str(file_path), 0o640)
    assert int(FilePerms.from_path(str(file_path))) == 0o640
    assert isinstance(FilePerms.user, FilePerms._FilePermProperty)


def test_path_to_unicode():
    assert fileutils.path_to_unicode('abc') == 'abc'
    assert fileutils.path_to_unicode(b'abc') == 'abc'


def test_replace_and_atomic_rename(tmp_path):
    src, dst = tmp_path / 'src', tmp_path / 'dst'
    src.write_text('one')
    fileutils.replace(str(src), str(dst))
    assert dst.read_text() == 'one' and not src.exists()

    src.write_text('two')
    with pytest.raises(OSError):
        fileutils.atomic_rename(str(src), str(dst))
    fileutils.atomic_rename(str(src), str(dst), overwrite=True)
    assert dst.read_text() == 'two' and not src.exists()

    other = tmp_path / 'other'
    src.write_text('three')
    fileutils.atomic_rename(str(src), str(other))
    assert other.read_text() == 'three' and not src.exists()


def test_atomic_save_options(tmp_path):
    dest = tmp_path / 'out.txt'
    with fileutils.atomic_save(str(dest), text_mode=True, part_file='p.tmp',
                               file_perms=0o600) as f:
        assert (tmp_path / 'p.tmp').exists()
        f.write('hello')
    assert dest.read_text() == 'hello'
    assert int(FilePerms.from_path(str(dest))) == 0o600

    # perms are copied from the file being replaced
    with fileutils.atomic_save(str(dest)) as f:
        f.write(b'bye')
    assert int(FilePerms.from_path(str(dest))) == 0o600

    with pytest.raises(TypeError):
        fileutils.AtomicSaver(str(dest), bogus=True)
    with pytest.raises(OSError):
        fileutils.AtomicSaver(str(dest), overwrite=False).setup()


def test_atomic_save_overwrite_part(tmp_path):
    dest = tmp_path / 'out.bin'
    (tmp_path / 'out.bin.part').write_bytes(b'stale')
    with fileutils.atomic_save(dest, overwrite_part=True) as f:
        f.write(b'fresh')
    assert dest.read_bytes() == b'fresh'


def test_iter_find_files_ignored_and_dirs(tmp_path):
    (tmp_path / 'keep.py').write_text('x')
    (tmp_path / 'skip.py').write_text('x')
    (tmp_path / 'pkg.py').mkdir()
    found = {os.path.basename(p) for p in
             iter_find_files(tmp_path, '*.py', ignored='skip*', include_dirs=True)}
    assert found == {'keep.py', 'pkg.py'}


def test_copy_tree(tmp_path):
    src = tmp_path / 'src'
    (src / 'sub').mkdir(parents=True)
    (src / 'a.txt').write_text('a')
    (src / 'sub' / 'b.txt').write_text('b')
    (src / 'skip.txt').write_text('s')
    os.symlink('a.txt', str(src / 'link'))
    dst = tmp_path / 'dst'
    dst.mkdir()

    fileutils.copy_tree(str(src), str(dst), symlinks=True,
                        ignore=lambda d, names: {'skip.txt'})
    assert (dst / 'sub' / 'b.txt').read_text() == 'b'
    assert os.readlink(str(dst / 'link')) == 'a.txt'
    assert not (dst / 'skip.txt').exists()

    # re-copying over existing symlinks collects errors
    with pytest.raises(fileutils.Error):
        fileutils.copy_tree(str(src), str(dst), symlinks=True)


def test_fileperms_set_unstringable():
    class _BadStr:
        def __str__(self):
            raise TypeError('no str')

    with pytest.raises(TypeError):
        FilePerms().user = _BadStr()


def test_set_cloexec_bad_fd(tmp_path):
    # a closed fd is silently ignored
    fd = os.open(str(tmp_path / 'f'), os.O_CREAT | os.O_WRONLY)
    os.close(fd)
    assert fileutils.set_cloexec(fd) is None


def test_atomicsaver_chmod_failure(tmp_path, monkeypatch):
    def _fail_chmod(*a, **kw):
        raise OSError('simulated chmod failure')

    monkeypatch.setattr(fileutils.os, 'chmod', _fail_chmod)
    saver = fileutils.AtomicSaver(str(tmp_path / 'out'), file_perms=0o600)
    with pytest.raises(OSError, match='chmod'):
        saver.setup()
    assert saver.part_file.closed


def test_atomicsaver_exc_with_missing_part(tmp_path):
    dest = tmp_path / 'out'
    saver = fileutils.AtomicSaver(str(dest))
    with pytest.raises(ZeroDivisionError):
        with saver:
            os.unlink(saver.part_path)
            1 / 0
    assert not dest.exists()


def test_copy_tree_nested_and_copystat_errors(tmp_path, monkeypatch):
    src = tmp_path / 'src'
    (src / 'sub').mkdir(parents=True)
    os.symlink('x', str(src / 'sub' / 'link'))
    dst = tmp_path / 'dst'
    fileutils.copy_tree(str(src), str(dst), symlinks=True)

    def _fail_copystat(s, d):
        raise OSError('simulated copystat failure')

    monkeypatch.setattr(fileutils, 'copystat', _fail_copystat)
    with pytest.raises(fileutils.Error) as exc_info:
        fileutils.copy_tree(str(src), str(dst), symlinks=True)
    errors = exc_info.value.args[0]
    assert any(e[0] == str(src / 'sub' / 'link') for e in errors)
    assert any('copystat' in e[2] for e in errors)


def _load_fileutils_copy(name):
    # execute a private copy of fileutils so platform branches can be
    # exercised without disturbing the already-imported module
    spec = importlib.util.spec_from_file_location(name, fileutils.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_platform_flags_without_fcntl(monkeypatch):
    monkeypatch.setattr(os, 'O_NOINHERIT', 0x1000000, raising=False)
    monkeypatch.setattr(os, 'O_BINARY', 0x2000000, raising=False)
    monkeypatch.setitem(sys.modules, 'fcntl', None)
    fu = _load_fileutils_copy('_fileutils_nofcntl')
    assert fu._TEXT_OPENFLAGS & 0x1000000
    assert fu._BIN_OPENFLAGS & 0x2000000
    assert not fu._TEXT_OPENFLAGS & 0x2000000
    assert fu.set_cloexec(0) is None


class _FakeReplaceFile:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        return self.result


def _load_nt_fileutils(monkeypatch, replace_result):
    import ctypes
    replace_file = _FakeReplaceFile(replace_result)
    wintypes = types.ModuleType('ctypes.wintypes')
    wintypes.DWORD = ctypes.c_ulong
    wintypes.LPVOID = ctypes.c_void_p
    monkeypatch.setitem(sys.modules, 'ctypes.wintypes', wintypes)
    monkeypatch.setattr(ctypes, 'wintypes', wintypes, raising=False)
    monkeypatch.setattr(ctypes, 'windll',
                        types.SimpleNamespace(kernel32=types.SimpleNamespace(
                            ReplaceFile=replace_file)), raising=False)
    monkeypatch.setattr(os, 'name', 'nt')
    fu = _load_fileutils_copy('_fileutils_nt')
    monkeypatch.setattr(os, 'name', 'posix')
    return fu, replace_file


def _fail_rename(err):
    def _rename(src, dst):
        raise OSError(err, os.strerror(err))
    return _rename


def test_nt_replace_and_atomic_rename(tmp_path, monkeypatch):
    fu, replace_file = _load_nt_fileutils(monkeypatch, replace_result=1)
    src, dst = tmp_path / 'src', tmp_path / 'dst'
    src.write_text('one')
    fu.atomic_rename(str(src), str(dst))
    assert dst.read_text() == 'one' and not src.exists()

    src.write_text('two')
    fu.atomic_rename(str(src), str(dst), overwrite=True)
    assert dst.read_text() == 'two' and not replace_file.calls

    monkeypatch.setattr(os, 'rename', _fail_rename(errno.EEXIST))
    fu.replace(b'src', b'dst')
    assert len(replace_file.calls) == 1


def test_nt_replace_failures(monkeypatch):
    fu, replace_file = _load_nt_fileutils(monkeypatch, replace_result=0)
    monkeypatch.setattr(os, 'rename', _fail_rename(errno.EEXIST))
    with pytest.raises(OSError, match='failed to replace'):
        fu.replace('src', 'dst')

    monkeypatch.setattr(os, 'rename', _fail_rename(errno.EACCES))
    with pytest.raises(OSError) as exc_info:
        fu.replace('src', 'dst')
    assert exc_info.value.errno == errno.EACCES
    assert len(replace_file.calls) == 1


def test_dummyfile():
    df = fileutils.DummyFile('/dev/null', 'w')
    with df:
        assert df.fileno() == -1
        assert df.read() == '' and df.readline() == ''
        assert df.readlines() == [] and df.tell() == 0
        df.flush()
        df.seek()
        df.truncate()
        df.write('x')
        df.writelines([])
    for method in (df.next, df.__next__):
        with pytest.raises(StopIteration):
            method()
    df.close()
    for name, args in [('flush', ()), ('read', ()), ('readline', ()),
                       ('readlines', ()), ('seek', ()), ('tell', ()),
                       ('truncate', ()), ('write', ('x',)),
                       ('writelines', ([],)), ('__enter__', ())]:
        with pytest.raises(ValueError):
            getattr(df, name)(*args)

