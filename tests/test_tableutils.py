from collections import namedtuple

import pytest

from boltons.tableutils import (Table, to_text, DictInputType,
                                 UnsupportedData)


class _BadStr:
    def __str__(self):
        raise ValueError('no str')


class _BadStrRepr(_BadStr):
    def __repr__(self):
        raise ValueError('no repr')


class _BadAttr:
    good = 1

    @property
    def bad(self):
        raise AttributeError('bad')


def test_table_lists():
    data_lists = [['id', 'name'],
                  [1, 'John Doe'],
                  [2, 'Dale Simmons']]
    t1 = Table(data_lists)
    assert set(t1.headers) == {'id', 'name'}
    assert len(t1) == 2
    assert 'John Doe' in repr(t1)

T2_REF_HTML = """<table>
<tr><th>id</th><td>1</td></tr>
<tr><th>name</th><td>John Doe</td></tr>
</table>"""

T3_REF_HTML = """<table>
<thead>
<tr><th>id</th><th>name</th></tr>
</thead>
<tbody>
<tr><td>1</td><td>John Doe</td></tr>
<tr><td>2</td><td>Dale Simmons</td></tr>
<tr><td>3</td><td>Kurt Rose</td></tr>
<tr><td>4</td><td>None</td></tr>
</tbody>
</table>"""


def test_table_dicts():
    data_dicts = [{'id': 1, 'name': 'John Doe'},
                  {'id': 2, 'name': 'Dale Simmons'}]
    t2 = Table.from_dict(data_dicts[0])
    t3 = Table.from_dict(data_dicts)
    t3.extend([[3, 'Kurt Rose'], [4]])

    assert set(t2.headers) == {'id', 'name'}
    assert len(t2) == 1
    # the sorted() stuff handles ordering differences between versions
    # TODO: should maybe change Table to sort the headers of dicts and such?
    assert sorted(t2.to_html()) == sorted(T2_REF_HTML)
    assert sorted(t3.to_html()) == sorted(T3_REF_HTML)
    assert t3.to_text()


def test_table_obj():
    class TestType:
        def __init__(self):
            self.greeting = 'hi'

    t4 = Table.from_object(TestType())
    assert len(t4) == 1
    assert 'greeting' in t4.headers



def test_to_text_empty_table():
    # used to raise ValueError from max() over an empty sequence
    assert Table([[]]).to_text() == ''


def test_to_text_none_headers():
    # used to raise AttributeError calling .center() on a None header
    t = Table([[None, 'b'], [1, 2]])
    lines = t.to_text().splitlines()
    header_cells = [c.strip() for c in lines[0].split(' | ')]
    # None headers render the same as None data cells
    assert header_cells[0] == 'None'


def test_to_text_no_headers():
    # used to raise IndexError; empty headers mean no header row or
    # separator rule, same as to_html
    t = Table([[], [1]])
    assert t.headers == []
    assert t.to_text() == '1'


def test_to_text_short_headers_padded():
    # used to raise IndexError; non-empty headers shorter than the
    # table width get padded with None cells, same as to_html
    t = Table([[1, 2]], headers=[])
    t.headers = ['a']
    lines = t.to_text().splitlines()
    header_cells = [c.strip() for c in lines[0].split(' | ')]
    assert header_cells == ['a', 'None']


def test_iterator_headers():
    # see #561
    t = Table([[1, 2]], headers=iter(['a', 'b']))
    assert t.headers == ['a', 'b']
    assert t.to_text().splitlines()[0] == 'a | b'

    t = Table.from_data([[1, 2]], headers=iter(['a', 'b']))
    assert t.headers == ['a', 'b']
    assert t.to_text().splitlines()[-1] == '1 | 2'


def test_headerless_extend_wider_row():
    # see #497
    t = Table([[1]], headers=[])
    t.extend([[2, 3]])
    assert t.to_text().splitlines() == ['1 | None', '2 |  3  ']


def test_to_html_bottom_metadata_after_table():
    # see #558
    t = Table([[1, 2]], headers=['a', 'b'], metadata={'k': 'v'})
    html = t.to_html(with_metadata='bottom')
    main_close = html.index('</table>')
    assert main_close < html.index('<br />') < html.index('<th>k</th>')
    assert html.endswith('</table>')
    assert html.count('<table>') == html.count('</table>') == 2


def test_to_text_fallbacks_and_maxlen():
    assert to_text(_BadStr()).startswith('<')
    assert 'object at' in to_text(_BadStrRepr())
    assert to_text('abcdefgh', maxlen=5) == 'ab...'


def test_object_input_skips_raising_attrs():
    t = Table.from_object(_BadAttr())
    assert 'good' in t.headers
    assert 'bad' not in t.headers
    t = Table.from_object(_BadAttr(), headers=['good', 'bad'])
    assert t[0] == [1, None]
    t = Table.from_object([_BadAttr(), _BadAttr()], headers=['good'])
    assert t[1] == [1]


def test_from_data_input_types():
    Point = namedtuple('Point', 'x y')
    t = Table.from_data([Point(1, 2), Point(3, 4)])
    assert t.headers == ['x', 'y']
    assert t[1] == [3, 4]
    assert Table.from_data(Point(5, 6))[0] == [5, 6]

    t = Table.from_data([(1, 2), (3, 4)])
    assert t.headers == []
    assert t[0] == [1, 2]
    assert Table.from_data((7, 8))[0] == [7, 8]

    t = Table.from_list([[1, 2]], headers=['a', 'b'])
    assert t[0] == [1, 2]
    assert Table.from_data([1, 2])[0] == [1, 2]


def test_from_data_degenerate():
    assert len(Table.from_data([1], max_depth=0)) == 0
    assert len(Table.from_data([], headers=['a'])) == 0
    t = Table.from_data(5, headers=None)
    assert t[0] == [5]
    assert repr(t) == 'Table([[5]])'


def test_nested_to_html():
    t = Table.from_data([{'a': {'x': 1}, 'b': 2}], max_depth=2)
    assert isinstance(t[0][0], Table)
    for orientation in ('horizontal', 'vertical'):
        html = t.to_html(orientation=orientation, max_depth=2)
        assert html.count('<table>') == 2
        assert '<td>2</td>' in html


def test_to_html_top_metadata_before_table():
    t = Table([[1, 2]], headers=['a', 'b'], metadata={'k': 'v'})
    html = t.to_html(with_metadata=True)
    assert html.index('<th>k</th>') < html.index('<br />') < html.index('<th>a</th>')


class _DictOnlyTable(Table):
    _input_types = [DictInputType()]


def test_unsupported_data():
    with pytest.raises(UnsupportedData):
        _DictOnlyTable.from_data(object())

    # unsupported nested cells are left as-is
    cell = object()
    t = _DictOnlyTable.from_data([{'a': cell}], max_depth=2)
    assert t[0] == [cell]


def test_to_html_bad_orientation():
    with pytest.raises(ValueError):
        Table([[1]]).to_html(orientation='diagonal')