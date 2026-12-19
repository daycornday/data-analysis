"""문서 cuped.md 의 예시 계산을 다시 하고, statsmodels OLS 결과와 맞는지 확인한다."""
import numpy as np
import pytest
import statsmodels.api as sm
from scipy.stats import norm

from playbook import (
    cuped_adjust,
    cuped_test,
    cuped_theta,
    fill_missing_pre,
    plain_test,
    regression_adjusted_effect,
    simulate_pre_post,
    variance_left,
)

N = 5_000
LIFT = 0.03


@pytest.fixture(scope="module")
def example():
    # 핵심 패턴의 가상 예시: 그룹당 5,000명, 진짜 효과 +3%, 시드 7
    return simulate_pre_post(N, LIFT, seed=7)


def test_doc_example_means(example):
    d = example
    assert d["x_c"].mean() == pytest.approx(22.41, abs=0.005)
    assert d["x_t"].mean() == pytest.approx(22.61, abs=0.005)
    assert d["y_c"].mean() == pytest.approx(22.40, abs=0.005)
    assert d["y_t"].mean() == pytest.approx(23.17, abs=0.005)


def test_doc_example_table(example):
    d = example
    p = plain_test(d["y_c"], d["y_t"])
    c = cuped_test(d["y_c"], d["x_c"], d["y_t"], d["x_t"])
    assert p.diff == pytest.approx(0.767, abs=5e-4)
    assert p.se == pytest.approx(0.505, abs=5e-4)
    assert p.p_value == pytest.approx(0.129, abs=5e-4)
    assert (p.ci_low, p.ci_high) == pytest.approx((-0.222, 1.756), abs=5e-4)
    assert c.diff == pytest.approx(0.637, abs=5e-4)
    assert c.se == pytest.approx(0.397, abs=5e-4)
    assert c.p_value == pytest.approx(0.108, abs=5e-4)
    assert (c.ci_low, c.ci_high) == pytest.approx((-0.140, 1.415), abs=5e-4)
    assert c.rho == pytest.approx(0.618, abs=5e-4)
    assert c.theta == pytest.approx(0.658, abs=5e-4)
    # 남은 분산 비율은 1 - ρ² 와 같다
    assert c.var_ratio == pytest.approx(float(variance_left(c.rho)), abs=1e-3)
    # 보정 없이 같은 표준오차를 얻으려면 필요한 인원
    assert N / c.var_ratio == pytest.approx(8_089, abs=1)


def test_estimate_shift_is_pre_imbalance(example):
    # 추정치가 0.767 에서 0.637 로 바뀐 만큼은 θ × (실험 전 평균 차이)다
    d = example
    c = cuped_test(d["y_c"], d["x_c"], d["y_t"], d["x_t"])
    p = plain_test(d["y_c"], d["y_t"])
    gap = d["x_t"].mean() - d["x_c"].mean()
    assert p.diff - c.diff == pytest.approx(c.theta * gap)
    assert gap == pytest.approx(0.197, abs=5e-4)


def test_doc_mde(example):
    d = example
    z = norm.ppf(0.975) + norm.ppf(0.8)
    p = plain_test(d["y_c"], d["y_t"])
    c = cuped_test(d["y_c"], d["x_c"], d["y_t"], d["x_t"])
    base = d["y_c"].mean()
    assert z * p.se / base == pytest.approx(0.063, abs=5e-4)
    assert z * c.se / base == pytest.approx(0.0496, abs=5e-4)


def test_theta_is_ols_slope(example):
    d = example
    x = np.r_[d["x_c"], d["x_t"]]
    y = np.r_[d["y_c"], d["y_t"]]
    slope = sm.OLS(y, sm.add_constant(x)).fit().params[1]
    assert cuped_theta(x, y) == pytest.approx(slope)
    adj = cuped_adjust(y, x)
    assert adj.mean() == pytest.approx(y.mean())
    assert adj.var(ddof=1) == pytest.approx(y.var(ddof=1) * (1 - np.corrcoef(x, y)[0, 1] ** 2))


def test_regression_matches_statsmodels(example):
    d = example
    y = np.r_[d["y_c"], d["y_t"]]
    t = np.r_[np.zeros(N), np.ones(N)]
    x = np.r_[d["x_c"], d["x_t"]]
    est, se = regression_adjusted_effect(y, t, x)
    ref = sm.OLS(y, sm.add_constant(np.column_stack([t, x]))).fit(cov_type="HC1")
    assert est == pytest.approx(ref.params[1])
    assert se == pytest.approx(ref.bse[1])
    # 회귀 계수와 CUPED 추정치는 같은 값이다
    c = cuped_test(d["y_c"], d["x_c"], d["y_t"], d["x_t"])
    assert est == pytest.approx(c.diff, abs=1e-4)
    assert se == pytest.approx(c.se, abs=1e-3)


def test_missing_pre_with_indicator():
    d = simulate_pre_post(N, LIFT, seed=7, missing_share=0.4)
    x = np.r_[d["x_c"], d["x_t"]]
    assert np.isnan(x).mean() == pytest.approx(0.4, abs=0.02)
    xf, m = fill_missing_pre(x)
    assert not np.isnan(xf).any() and set(np.unique(m)) == {0.0, 1.0}
    y = np.r_[d["y_c"], d["y_t"]]
    t = np.r_[np.zeros(N), np.ones(N)]
    est, se = regression_adjusted_effect(y, t, np.column_stack([xf, m]))
    ref = sm.OLS(y, sm.add_constant(np.column_stack([t, xf, m]))).fit(cov_type="HC1")
    assert est == pytest.approx(ref.params[1])
    assert se == pytest.approx(ref.bse[1])
    assert se < plain_test(d["y_c"], d["y_t"]).se


@pytest.mark.parametrize("rho,left", [(0.3, 0.91), (0.5, 0.75), (0.7, 0.51), (0.8, 0.36), (0.9, 0.19)])
def test_doc_rho_table(rho, left):
    assert float(variance_left(rho)) == pytest.approx(left)


def test_invalid_inputs():
    with pytest.raises(ValueError):
        cuped_theta([1.0, 1.0, 1.0], [1.0, 2.0, 3.0])
    with pytest.raises(ValueError):
        variance_left(1.2)
    with pytest.raises(ValueError):
        cuped_test([1.0, 2.0], [1.0], [1.0, 2.0], [1.0, 2.0])


def _repeat(lift, base_seed, reps):
    plain_hits, cuped_hits = 0, 0
    for i in range(reps):
        d = simulate_pre_post(N, lift, seed=base_seed + i)
        plain_hits += plain_test(d["y_c"], d["y_t"]).p_value < 0.05
        cuped_hits += cuped_test(d["y_c"], d["x_c"], d["y_t"], d["x_t"]).p_value < 0.05
    return plain_hits / reps, cuped_hits / reps


def test_doc_repeated_power_and_false_positive():
    # 판단 기준 3절: 2,000번 반복. 진짜 효과 +3%면 검정력, 0이면 거짓 양성
    assert _repeat(LIFT, 100_000, 2_000) == pytest.approx((0.2735, 0.404))
    assert _repeat(0.0, 200_000, 2_000) == pytest.approx((0.0485, 0.054))


def test_doc_bias_table_and_in_experiment_covariate():
    # 판단 기준 3절 표의 추정치 평균, 표준편차와 4절의 실험 기간 중 지표 보정
    plain, cuped, during = [], [], []
    for i in range(2_000):
        d = simulate_pre_post(N, LIFT, seed=100_000 + i)
        plain.append(plain_test(d["y_c"], d["y_t"]).diff)
        cuped.append(cuped_test(d["y_c"], d["x_c"], d["y_t"], d["x_t"]).diff)
        during.append(cuped_test(d["y_c"], d["during_c"], d["y_t"], d["during_t"]).diff)
    true = np.exp(2.85 + 0.75**2 / 2) * LIFT
    assert true == pytest.approx(0.687, abs=5e-4)
    assert np.mean(plain) == pytest.approx(0.696, abs=5e-4)
    assert np.mean(cuped) == pytest.approx(0.697, abs=5e-4)
    assert np.std(plain, ddof=1) == pytest.approx(0.511, abs=5e-4)
    assert np.std(cuped, ddof=1) == pytest.approx(0.412, abs=5e-4)
    assert np.mean(during) == pytest.approx(0.006, abs=5e-4)
    assert np.std(during, ddof=1) == pytest.approx(0.039, abs=5e-4)


def test_doc_missing_power():
    # 핵심 패턴: 40%가 실험 전 기록이 없을 때 2,000번 반복한 검정력
    t = np.r_[np.zeros(N), np.ones(N)]
    plain_hits, cuped_hits = 0, 0
    for i in range(2_000):
        d = simulate_pre_post(N, LIFT, seed=300_000 + i, missing_share=0.4)
        plain_hits += plain_test(d["y_c"], d["y_t"]).p_value < 0.05
        xf, m = fill_missing_pre(np.r_[d["x_c"], d["x_t"]])
        est, se = regression_adjusted_effect(np.r_[d["y_c"], d["y_t"]], t, np.column_stack([xf, m]))
        cuped_hits += 2 * norm.sf(abs(est / se)) < 0.05
    assert plain_hits / 2_000 == pytest.approx(0.2665)
    assert cuped_hits / 2_000 == pytest.approx(0.329)
