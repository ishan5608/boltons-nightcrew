import io
import mailbox

import pytest

from boltons import mboxutils
from boltons.mboxutils import mbox_readonlydir


def _make_box(tmp_path, content, toc, maxmem=1024 * 1024):
    box = mbox_readonlydir(str(tmp_path / 'box'), maxmem=maxmem)
    box._file.close()
    box._file = io.StringIO(content)
    box._toc = dict(toc)
    box._file_length = len(content)
    box._pending = True
    # text-friendly hooks so the str-based copy loop terminates
    box._pre_mailbox_hook = lambda f: None
    box._pre_message_hook = lambda f: None
    box._post_message_hook = lambda f: None
    return box


@pytest.fixture
def text_tempfile(monkeypatch):
    monkeypatch.setattr(mboxutils.tempfile, 'TemporaryFile', io.StringIO)


def test_flush_nothing_pending(tmp_path):
    box = mbox_readonlydir(str(tmp_path / 'box'))
    box._pending_sync = True
    box.flush()
    assert box._pending_sync is False
    box.flush()  # no pending work at all
    box.close()


def test_flush_size_changed(tmp_path):
    box = _make_box(tmp_path, 'AAAABBBB', {0: (0, 4), 1: (4, 8)})
    box._file_length = 3
    with pytest.raises(mailbox.ExternalClashError):
        box.flush()


@pytest.mark.parametrize('maxmem', [1024, 0])
def test_flush_truncates(tmp_path, maxmem, text_tempfile):
    box = _make_box(tmp_path, 'AAAABBBBCCCC', {0: (0, 4), 2: (8, 12)},
                    maxmem=maxmem)
    box.flush()
    assert box._file.getvalue() == 'AAAACCCC'
    assert box._toc == {0: (0, 4), 2: (4, 8)}
    assert box._file_length == 8
    assert box._pending is False
    assert box._pending_sync is False


def test_flush_relocks(tmp_path, monkeypatch, text_tempfile):
    calls = []
    monkeypatch.setattr(mboxutils.mailbox, '_lock_file',
                        lambda f, dotlock=True: calls.append(dotlock))
    box = _make_box(tmp_path, 'AAAABBBB', {1: (4, 8)})
    box._locked = True
    box.flush()
    assert box._file.getvalue() == 'BBBB'
    assert calls == [False]


def test_copy_message(tmp_path):
    box = _make_box(tmp_path, 'xxHELLOyy', {5: (2, 7)})
    out = io.StringIO()
    out.write('--')
    assert box._copy_message(5, out) == (2, 7)
    assert out.getvalue() == '--HELLO'


def test_copy_back_incremental(tmp_path):
    box = _make_box(tmp_path, '', {}, maxmem=1)
    box._file_length = 9000
    src = io.StringIO('z' * 9000)
    box._copy_back(src)
    assert box._file.getvalue() == 'z' * 9000
