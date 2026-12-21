import pytest

from boltons.statsutils import (Stats, mode, describe, iqr, trimean,
                                median_abs_dev, rel_std_dev)


def _pearson_type_for(skewness, kurtosis):
    stats = Stats([0])
    stats.skewness = skewness
    stats.kurtosis = kurtosis
    return stats.pearson_type


def test_stats_basic():
    da = Stats(range(20))
    assert da.mean == 9.5
    assert round(da.std_dev, 2) == 5.77
    assert da.variance == 33.25
    assert da.skewness == 0
    assert round(da.kurtosis, 1) == 1.9
    assert da.median == 9.5


def test_pearson_type_covers_kappa_ge_zero():
    assert Stats([8, 4, 4, 4, 5, 1, 6, 5]).pearson_type == 4
    assert Stats([5, 5, 2, 4, 5, 9, 5, 5]).pearson_type == 5
    assert Stats([0, 0, 0, 0, 0, 0, -11, 17]).pearson_type == 6


def test_mode():
    assert Stats([2, 1, 3, 1]).mode == 1
    # ties resolve to the value seen first in the data
    assert mode([1, 1, 2, 2, 3]) == 1
    # non-numeric, categorical data is supported
    assert mode(['a', 'b', 'b', 'c', 'c', 'c']) == 'c'
    # empty data falls back to the configured default
    assert Stats([], default=None).mode is None


def test_pearson_type_zero_denominator():
    # Supply exact moments to exercise c0 == 0, c2 == 0, and the
    # normal-distribution boundary without sampling noise.
    for skewness, kurtosis, expected in ((2.0, 3.0, 1),
                                         (2.0, 9.0, 3),
                                         (0.0, 3.0, 0)):
        assert _pearson_type_for(skewness, kurtosis) == expected


def test_pearson_type_symmetric_and_beta():
    assert _pearson_type_for(0.0, 2.0) == 2
    assert _pearson_type_for(0.0, 4.0) == 7
    # c0 > 0 and c2 < 0 give a negative kappa
    assert _pearson_type_for(1.0, 2.0) == 1


def test_container_protocol_and_sorted_access():
    stats = Stats([3, 1, 2])
    assert len(stats) == 3
    assert list(stats) == [3, 1, 2]
    presorted = Stats([1, 2, 3], is_sorted=True)
    assert presorted.max == 3
    assert presorted.median == 2
    no_copy = Stats([3, 1, 2], use_copy=False)
    assert no_copy.median == 2
    assert no_copy.data == [3, 1, 2]


def test_robust_measures():
    assert iqr([1, 2, 3, 4, 5]) == 2
    assert trimean(range(97)) == 48.0
    assert median_abs_dev(range(97)) == 24.0
    assert Stats(range(97)).mad == 24.0
    assert round(rel_std_dev(range(97)), 3) == 0.583


def test_degenerate_moments_use_defaults():
    assert rel_std_dev([-1, 1], default=None) is None
    stats = Stats([5], default=-1)
    assert stats.skewness == -1
    assert stats.kurtosis == 0.0


def test_get_quantile_bounds_and_empty():
    with pytest.raises(ValueError):
        Stats([1]).get_quantile(1.5)
    assert Stats([], default='empty').get_quantile(0.5) == 'empty'


def test_get_zscore():
    assert Stats([1, 3]).get_zscore(5) == 3.0
    flat = Stats([2, 2])
    assert flat.get_zscore(2) == 0
    assert flat.get_zscore(3) == float('inf')
    assert flat.get_zscore(1) == float('-inf')
    with pytest.raises(ZeroDivisionError):
        flat.get_zscore(float('nan'))


def test_trim_relative():
    stats = Stats(list(range(10, 0, -1)))
    assert stats.mean == 5.5
    stats.trim_relative(0.2)
    assert stats.data == [3, 4, 5, 6, 7, 8]
    assert stats.mean == 5.5
    small = Stats([1, 2])
    small.trim_relative(0.1)
    assert small.data == [1, 2]
    with pytest.raises(ValueError):
        small.trim_relative(0.5)


def test_histogram_bins_variants():
    assert Stats([]).get_histogram_counts() == [(0.0, 0)]
    assert Stats([0, 2]).get_histogram_counts() == [(0.0, 1), (1.0, 1)]
    data = list(range(10))
    assert Stats(data).get_histogram_counts(bins=2) == [(0.0, 5), (4.5, 5)]
    assert (Stats(data).get_histogram_counts(bins=[5.0])
            == [(0.0, 5), (5.0, 5)])
    assert Stats(data)._get_bin_bounds(with_max=True)[-1] == 9.0
    assert Stats([1] * 5)._get_bin_bounds(with_max=True) == [1.0, 1.0]
    with pytest.raises(ValueError):
        Stats(data).get_histogram_counts(bins=[object()])
    with pytest.raises(TypeError):
        Stats(data).get_histogram_counts(bogus=1)


def test_format_histogram():
    data = list(range(20)) + list(range(5, 15)) + [10]
    text = Stats(data).format_histogram(width=30)
    assert text.splitlines()[0] == ' 0.0:  5 #########'
    text = Stats([0, 2]).format_histogram(format_bin=lambda b: '%sms' % b)
    assert text.startswith('0.0ms: 1 ')


def test_describe_formats():
    stats = Stats(range(1, 8))
    as_dict = stats.describe()
    assert as_dict['mean'] == 4.0 and as_dict['0.5'] == 4
    as_list = stats.describe(quantiles=[0.5], format='list')
    assert [k for k, _ in as_list] == ['count', 'mean', 'std_dev', 'mad',
                                       'min', '0.5', 'max']
    assert describe(range(7), format='text').splitlines()[0] == 'count:    7'
    with pytest.raises(ValueError):
        stats.describe(format='html')


def test_histogram_zero_interquartile_range():
    for data in ([5] * 10, [0] * 10 + [100]):
        counts = Stats(data).get_histogram_counts()
        assert counts == [(float(min(data)), len(data))]


def test_sorted_measures_keep_data_order():
    # see #534
    stats = Stats([2, 1, 2, 1])
    assert stats.median == 1.5
    assert stats.mode == 2
    assert stats.data == [2, 1, 2, 1]


def test_clear_cache_resets_is_sorted():
    # see #570
    stats = Stats([1, 2, 3], is_sorted=True)
    assert stats.min == 1
    stats.data.append(0)
    stats.clear_cache()
    assert stats.min == 0
    assert stats.median == 1.5


def test_format_histogram_counts_all_zero():
    # see #529
    from boltons.statsutils import format_histogram_counts

    assert format_histogram_counts([(0.0, 0), (1.0, 0)]) == '0.0: 0 |\n1.0: 0 |'


def test_pearson_type_unclassifiable(monkeypatch):
    # NaN kurtosis matches none of the symmetric comparisons
    assert Stats._pearson_symmetric_type(float('nan'), 2) is None
    monkeypatch.setattr(Stats, '_pearson_symmetric_type',
                        staticmethod(lambda beta2, precision: None))
    with pytest.raises(RuntimeError):
        _pearson_type_for(0.0, 3.0)


def test_bin_bounds_small_data_explicit_count():
    assert Stats([0, 3, 6])._get_bin_bounds(2) == [0.0, 3.0]
    assert Stats([0, 3, 6])._get_bin_bounds(2, with_max=True)[-1] == 6.0


def test_histogram_bins_list_starting_at_min():
    counts = Stats(list(range(10))).get_histogram_counts(bins=[0, 5])
    assert counts == [(0.0, 5), (5.0, 5)]


def test_format_histogram_counts_terminal_size_fallback(monkeypatch):
    import shutil
    from boltons.statsutils import format_histogram_counts

    def _raise():
        raise OSError('no terminal')

    monkeypatch.setattr(shutil, 'get_terminal_size', _raise)
    text = format_histogram_counts([(0.0, 1), (1.0, 2)])
    assert text.splitlines()[1].startswith('1.0: 2 ')
    assert len(text.splitlines()[1]) <= 80
