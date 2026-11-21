"""문서의 SRM 예시 계산을 다시 하고, scipy.stats.chisquare 결과와 맞는지 확인한다."""
import numpy as np
import pytest
from scipy.stats import chisquare
from statsmodels.stats.proportion import proportions_ztest

from playbook import cumulative_srm_pvalues, srm_by_segment, srm_test


def test_doc_basic_example():
    # 판단 기준 2절: 10만 명, 50.6 : 49.4
    r = srm_test([50_600, 49_400])
    assert r.chi2 == pytest.approx(14.4)
    assert r.p_value == pytest.approx(0.000148, abs=5e-7)
    assert r.flagged


@pytest.mark.parametrize(
    "total,chi2_expected,p_expected",
    [(2_000, 0.29, 0.59), (10_000, 1.44, 0.23), (50_000, 7.20, 0.0073), (100_000, 14.40, 0.00015)],
)
def test_doc_size_table(total, chi2_expected, p_expected):
    a = round(total * 0.506)
    r = srm_test([a, total - a])
    assert r.chi2 == pytest.approx(chi2_expected, abs=0.005)
    assert r.p_value == pytest.approx(p_expected, rel=0.02)


def test_matches_scipy_with_uneven_ratio():
    # 판단 기준 2절: 90 : 10 설계. 비율은 합이 1이 아니어도 된다
    r = srm_test([90_500, 9_500], ratios=[90, 10])
    ref = chisquare([90_500, 9_500], [90_000, 10_000])
    assert r.chi2 == pytest.approx(ref.statistic) == pytest.approx(27.78, abs=0.005)
    assert r.p_value == pytest.approx(ref.pvalue)
    assert r.p_value == pytest.approx(1.4e-7, rel=0.05)


def test_three_groups_match_scipy():
    obs = [33_500, 33_200, 33_300]
    r = srm_test(obs)
    assert r.p_value == pytest.approx(chisquare(obs).pvalue)
    assert list(r.expected) == pytest.approx([100_000 / 3] * 3)


def test_doc_segment_table():
    # 핵심 패턴: 전체로는 SRM, 쪼개 보면 모바일 웹만 어긋난다
    seg = {
        "앱 안드로이드": [20_110, 20_030],
        "앱 iOS": [15_020, 14_980],
        "모바일 웹": [9_950, 9_010],
        "PC 웹": [5_040, 4_990],
    }
    out = srm_by_segment(seg)
    assert out["전체"].observed_share[1] == pytest.approx(0.4944, abs=0.00005)
    assert out["전체"].p_value == pytest.approx(0.00042, abs=0.000005)
    assert out["전체"].flagged
    assert out["모바일 웹"].p_value == pytest.approx(8.7e-12, rel=0.01)
    assert [name for name, r in out.items() if r.flagged] == ["모바일 웹", "전체"]


def simulate_dropout(seed=1, n=200_000, light_share=0.3, drop=0.2):
    # 판단 기준 1절의 가상 실험. 처치 효과는 0인데 실험군의 가벼운 유저 일부가 로그 전에 빠진다
    rng = np.random.default_rng(seed)
    arm = rng.integers(0, 2, n)
    light = rng.random(n) < light_share
    conv = rng.random(n) < np.where(light, 0.02, 0.08)
    logged = ~((arm == 1) & light & (rng.random(n) < drop))
    return arm, light, conv, logged


def summarize(arm, light, conv, mask):
    n = [int((mask & (arm == g)).sum()) for g in (0, 1)]
    c = [int((mask & (arm == g) & conv).sum()) for g in (0, 1)]
    light_share = [(mask & (arm == g) & light).sum() / n[g] for g in (0, 1)]
    p_conv = proportions_ztest([c[1], c[0]], [n[1], n[0]])[1]
    return n, [c[g] / n[g] for g in (0, 1)], light_share, p_conv, srm_test(n).p_value


def test_doc_dropout_example():
    arm, light, conv, logged = simulate_dropout()
    n, rate, _, p_conv, p_srm = summarize(arm, light, conv, np.ones_like(logged))
    assert n == [100_189, 99_811]
    assert rate == pytest.approx([0.0620, 0.0627], abs=0.00005)
    assert p_conv == pytest.approx(0.46, abs=0.005)
    assert p_srm == pytest.approx(0.40, abs=0.005)

    n, rate, light_share, p_conv, p_srm = summarize(arm, light, conv, logged)
    assert n == [100_189, 93_893]
    assert rate == pytest.approx([0.0620, 0.0655], abs=0.00005)
    assert rate[1] / rate[0] - 1 == pytest.approx(0.057, abs=0.0005)
    assert p_conv == pytest.approx(0.0016, abs=0.00005)
    assert p_srm == pytest.approx(2.5e-46, rel=0.02)
    assert light_share == pytest.approx([0.305, 0.256], abs=0.0005)


def test_doc_daily_peeking_table():
    # 판단 기준 3절: 배정이 멀쩡한 실험을 14일 동안 매일 누적 점검했을 때 경보 비율
    rng = np.random.default_rng(7)
    sims, per_day, days = 10_000, 7_000, 14
    treat = rng.binomial(per_day, 0.5, size=(sims, days))
    p = np.array([cumulative_srm_pvalues(np.column_stack([per_day - t, t])) for t in treat])
    expected = {0.05: (0.051, 0.217), 0.01: (0.011, 0.054), 0.001: (0.0006, 0.0055), 0.0005: (0.0002, 0.0028)}
    for alpha, (last, anyday) in expected.items():
        assert (p[:, -1] < alpha).mean() == pytest.approx(last, abs=0.0005)
        assert (p < alpha).any(axis=1).mean() == pytest.approx(anyday, abs=0.0005)


def test_cumulative_finds_start_day():
    # 5일째부터 실험군이 하루 3%씩 덜 들어오면, 누적 p값이 며칠 뒤에 판정선을 넘는다
    daily = np.array([[5_000, 5_000]] * 4 + [[5_000, 4_850]] * 10)
    p = cumulative_srm_pvalues(daily)
    assert p[:4] == pytest.approx([1.0] * 4)
    first = int(np.argmax(p < 0.0005))
    assert 4 < first < 14
    assert p[-1] == pytest.approx(srm_test(daily.sum(axis=0)).p_value)


def test_invalid_inputs():
    with pytest.raises(ValueError):
        srm_test([100])
    with pytest.raises(ValueError):
        srm_test([0, 0])
    with pytest.raises(ValueError):
        srm_test([10, 10], ratios=[1, 1, 1])
    with pytest.raises(ValueError):
        srm_test([10, 10], ratios=[1, 0])
    with pytest.raises(ValueError):
        srm_by_segment({"a": [1, 2], "b": [1, 2, 3]})
    with pytest.raises(ValueError):
        cumulative_srm_pvalues([1, 2])
