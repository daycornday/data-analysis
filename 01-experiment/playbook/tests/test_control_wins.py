"""문서의 '대조군이 이겼을 때' 예시 계산을 다시 하고, statsmodels 결과와 맞는지 확인한다."""
import numpy as np
import pytest
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest

from playbook import compare_slices, diff_with_ci, power_given_n, srm_test, verdict

EXAMPLE_A = (2_011, 20_113, 1_869, 19_887)
EXAMPLE_B = (500, 5_000, 470, 5_000)
WEEKS = {"1주차": (2_081, 21_000, 1_911, 21_000), "2주차": (2_115, 21_000, 2_116, 21_000)}
SEGMENTS = {"신규": (1_253, 11_929, 1_250, 11_946), "기존": (758, 8_184, 619, 7_941)}


def matches_statsmodels(x0, n0, x1, n1):
    r = diff_with_ci(x0, n0, x1, n1)
    z, p = proportions_ztest([x1, x0], [n1, n0])
    lo, hi = confint_proportions_2indep(x1, n1, x0, n0, method="wald", compare="diff")
    assert r.z == pytest.approx(z)
    assert r.p_value == pytest.approx(p)
    assert (r.ci_low, r.ci_high) == pytest.approx((lo, hi))
    return r


def test_doc_example_a():
    # 판단 기준 1절: 그룹당 약 2만 명, 대조군 승
    r = matches_statsmodels(*EXAMPLE_A)
    assert srm_test([EXAMPLE_A[1], EXAMPLE_A[3]]).p_value == pytest.approx(0.26, abs=0.005)
    assert (r.rate0, r.rate1) == pytest.approx((0.1000, 0.0940), abs=0.00005)
    assert r.diff == pytest.approx(-0.0060, abs=0.00005)
    assert r.diff / r.rate0 == pytest.approx(-0.060, abs=0.0005)
    assert r.z == pytest.approx(-2.03, abs=0.005)
    assert r.p_value == pytest.approx(0.042, abs=0.0005)
    assert (r.ci_low, r.ci_high) == pytest.approx((-0.0118, -0.0002), abs=0.00005)
    assert r.verdict == "대조군 승"
    assert r.mde == pytest.approx(0.0086, abs=0.00005)


def test_doc_example_b():
    # 판단 기준 2절: 같은 -0.60%p인데 그룹당 5천 명이면 판단 불가
    r = matches_statsmodels(*EXAMPLE_B)
    assert r.diff == pytest.approx(-0.0060)
    assert r.p_value == pytest.approx(0.31, abs=0.005)
    assert (r.ci_low, r.ci_high) == pytest.approx((-0.0176, 0.0056), abs=0.00005)
    assert r.verdict == "판단 불가"
    assert r.mde == pytest.approx(0.0174, abs=0.00005)


def test_doc_weekly_table():
    # 판단 기준 3절: 14일을 합치면 아슬아슬한 대조군 승, 주차로 나누면 손해가 1주차에 몰림
    out = compare_slices(WEEKS)
    w1, w1_adj = out["1주차"]
    w2, _ = out["2주차"]
    assert (w1.rate0, w1.rate1) == pytest.approx((0.0991, 0.0910), abs=0.00005)
    assert w1.p_value == pytest.approx(0.0047, abs=0.00005)
    assert w1_adj == pytest.approx(0.0094, abs=0.00005)
    assert (w1.ci_low, w1.ci_high) == pytest.approx((-0.0137, -0.0025), abs=0.00005)
    assert w2.diff == pytest.approx(0.00005, abs=0.000005)
    assert w2.p_value == pytest.approx(0.99, abs=0.005)
    assert (w1.verdict, w2.verdict) == ("대조군 승", "판단 불가")

    total = diff_with_ci(*np.sum(list(WEEKS.values()), axis=0))
    assert (total.rate0, total.rate1) == pytest.approx((0.0999, 0.0959), abs=0.00005)
    assert total.p_value == pytest.approx(0.0497, abs=0.00005)
    assert total.ci_high == pytest.approx(0.0, abs=0.00001) and total.ci_high < 0
    assert total.verdict == "대조군 승"


def test_doc_segment_table():
    # 판단 기준 4절: 예시 A를 신규와 기존으로 나눈 것. 합치면 예시 A와 같아야 한다
    assert tuple(np.sum(list(SEGMENTS.values()), axis=0)) == EXAMPLE_A
    out = compare_slices(SEGMENTS)
    new, new_adj = out["신규"]
    old, old_adj = out["기존"]
    assert (new.rate0, new.rate1) == pytest.approx((0.1050, 0.1046), abs=0.00005)
    assert (old.rate0, old.rate1) == pytest.approx((0.0926, 0.0779), abs=0.00005)
    assert new.p_value == pytest.approx(0.92, abs=0.005)
    assert old.p_value == pytest.approx(0.00086, abs=0.000005)
    ref = multipletests([new.p_value, old.p_value], method="holm")[1]
    assert [new_adj, old_adj] == pytest.approx(list(ref))
    assert old_adj == pytest.approx(0.0017, abs=0.00005)
    assert (new.verdict, old.verdict) == ("판단 불가", "대조군 승")


def test_doc_not_significantly_worse():
    # 안티패턴 4: 실제로 -0.5%p 나쁜 안을 그룹당 5천 명으로 돌리면, 87%는 "유의하게 지지 않음"으로 통과한다
    analytic = 1 - power_given_n(0.10, -0.005, 5_000)
    assert analytic == pytest.approx(0.87, abs=0.005)
    rng = np.random.default_rng(3)
    n, sims = 5_000, 20_000
    x0 = rng.binomial(n, 0.10, sims)
    x1 = rng.binomial(n, 0.095, sims)
    pooled = (x0 + x1) / (2 * n)
    z = (x1 - x0) / n / np.sqrt(pooled * (1 - pooled) * 2 / n)
    assert (z > -1.959964).mean() == pytest.approx(analytic, abs=0.01)


@pytest.mark.parametrize(
    "lo,hi,expected",
    [(0.001, 0.01, "실험군 승"), (-0.01, -0.001, "대조군 승"), (-0.01, 0.01, "판단 불가"), (0.0, 0.01, "판단 불가")],
)
def test_verdict(lo, hi, expected):
    assert verdict(lo, hi) == expected


def test_invalid_inputs():
    with pytest.raises(ValueError):
        verdict(0.01, -0.01)
    with pytest.raises(ValueError):
        compare_slices({})
    with pytest.raises(ValueError):
        diff_with_ci(10, 0, 5, 100)
