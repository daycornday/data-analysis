"""CUPED(Controlled-experiment Using Pre-Experiment Data).

문서 docs/methods/cuped.md 의 계산을 코드로 옮겼다.
실험 기간 지표 Y에서 같은 사람의 실험 전 지표 X로 설명되는 부분을 빼고 두 그룹을 비교한다.
θ는 두 그룹을 합친 데이터로 한 번만 구한다. 그룹마다 따로 구하면 추정치가 흔들린다.
"""
from collections import namedtuple

import numpy as np
from scipy.stats import norm

CupedResult = namedtuple(
    "CupedResult", "diff se p_value ci_low ci_high theta rho var_ratio"
)


def cuped_theta(x, y):
    """θ = Cov(X, Y) / Var(X). Y를 X로 회귀한 기울기다."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.shape != y.shape or x.ndim != 1 or len(x) < 2:
        raise ValueError("x와 y는 길이가 같은 1차원 배열이어야 한다")
    vx = x.var(ddof=1)
    if vx == 0:
        raise ValueError("x의 분산이 0이면 보정할 수 없다")
    return float(np.cov(x, y, ddof=1)[0, 1] / vx)


def cuped_adjust(y, x, theta=None):
    """Y_cuped = Y - θ (X - X̄). theta 를 비우면 이 데이터로 구한다."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if theta is None:
        theta = cuped_theta(x, y)
    return y - theta * (x - x.mean())


def _diff_test(a, b, alpha):
    diff = b.mean() - a.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    z = diff / se
    zc = norm.ppf(1 - alpha / 2)
    return float(diff), float(se), float(2 * norm.sf(abs(z))), float(diff - zc * se), float(diff + zc * se)


def cuped_test(y_control, x_control, y_treat, x_treat, alpha=0.05):
    """CUPED로 보정한 두 그룹 평균 차이(실험군 - 대조군)를 검정한다.

    θ와 X̄는 두 그룹을 합쳐서 구한다. 표본이 수천 명 이상인 실험을 가정해 정규 근사를 쓴다.
    var_ratio 는 보정 후 분산 ÷ 보정 전 분산(두 그룹 합친 값)이고, 1 - ρ²에 가깝다.
    """
    yc, xc = np.asarray(y_control, float), np.asarray(x_control, float)
    yt, xt = np.asarray(y_treat, float), np.asarray(x_treat, float)
    if len(yc) != len(xc) or len(yt) != len(xt):
        raise ValueError("그룹마다 x와 y의 길이가 같아야 한다")
    x = np.concatenate([xc, xt])
    y = np.concatenate([yc, yt])
    theta = cuped_theta(x, y)
    xbar = x.mean()
    ac = yc - theta * (xc - xbar)
    at = yt - theta * (xt - xbar)
    diff, se, p, lo, hi = _diff_test(ac, at, alpha)
    rho = float(np.corrcoef(x, y)[0, 1])
    var_ratio = float(np.concatenate([ac, at]).var(ddof=1) / y.var(ddof=1))
    return CupedResult(diff, se, p, lo, hi, theta, rho, var_ratio)


def plain_test(y_control, y_treat, alpha=0.05):
    """보정 없는 두 그룹 평균 차이 검정. cuped_test 와 같은 모양으로 돌려준다."""
    yc, yt = np.asarray(y_control, float), np.asarray(y_treat, float)
    diff, se, p, lo, hi = _diff_test(yc, yt, alpha)
    return CupedResult(diff, se, p, lo, hi, 0.0, float("nan"), 1.0)


def variance_left(rho):
    """상관이 rho 일 때 CUPED 후 남는 분산의 비율 1 - ρ². 같은 검정력에 필요한 표본 비율과 같다."""
    rho = np.asarray(rho, dtype=float)
    if np.any(np.abs(rho) > 1):
        raise ValueError("상관계수는 -1과 1 사이여야 한다")
    return 1 - rho**2


def fill_missing_pre(x):
    """실험 전 기록이 없는(NaN) 사람은 0으로 채우고 결측 표시 열을 함께 돌려준다.

    회귀식 y ~ 처치 + x_filled + missing 에 두 열을 같이 넣는다.
    """
    x = np.asarray(x, dtype=float)
    missing = np.isnan(x)
    return np.where(missing, 0.0, x), missing.astype(float)


def regression_adjusted_effect(y, treat, covariates):
    """y ~ 1 + treat + covariates 를 최소제곱으로 풀고 treat 계수와 표준오차를 돌려준다.

    공변량이 실험 전 지표 하나면 이 계수가 CUPED 추정치와 같다.
    결측 표시처럼 공변량이 여러 개일 때 한 번에 쓴다. 표준오차는 이분산에 강한 HC1이다.
    """
    y = np.asarray(y, float)
    t = np.asarray(treat, float)
    cov = np.asarray(covariates, float)
    if cov.ndim == 1:
        cov = cov[:, None]
    X = np.column_stack([np.ones_like(t), t, cov])
    n, k = X.shape
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    resid = y - X @ beta
    meat = (X * resid[:, None] ** 2).T @ X
    vcov = xtx_inv @ meat @ xtx_inv * n / (n - k)
    return float(beta[1]), float(np.sqrt(vcov[1, 1]))


def simulate_pre_post(n_per_group, lift=0.0, seed=0, missing_share=0.0, rho_target=0.7):
    """문서 예시용 가상 데이터. 1인당 주문 금액(천 원)처럼 오른쪽 꼬리가 긴 값을 만든다.

    사람마다 평소 수준 u(로그정규)가 있고, 실험 전 X와 실험 기간 Y는 u에 각자의 잡음을 곱한 값이다.
    실험군의 Y에만 (1 + lift)를 곱한다. missing_share 만큼은 실험 전 기록이 없다(NaN).
    rho_target 은 대략의 X, Y 상관을 정하는 손잡이이고 정확한 값은 아니다.
    돌려주는 값: dict(x_c, y_c, x_t, y_t, during_c, during_t)
    during 은 실험 기간 중에 같이 측정된 지표(처치 영향을 받는 값)로, 잘못된 공변량 예시에 쓴다.
    """
    rng = np.random.default_rng(seed)
    # 잡음 크기는 rho_target 에 맞춰 대략 고른다
    s_noise = np.sqrt(max(1 - rho_target, 0.05)) * 0.9

    def group(mult):
        u = rng.lognormal(mean=2.85, sigma=0.75, size=n_per_group)
        x = u * rng.lognormal(-s_noise**2 / 2, s_noise, n_per_group)
        y = u * rng.lognormal(-s_noise**2 / 2, s_noise, n_per_group) * mult
        during = 0.5 * y + rng.normal(0, 1.0, n_per_group)
        if missing_share > 0:
            x = np.where(rng.random(n_per_group) < missing_share, np.nan, x)
        return x, y, during

    x_c, y_c, d_c = group(1.0)
    x_t, y_t, d_t = group(1.0 + lift)
    return dict(x_c=x_c, y_c=y_c, x_t=x_t, y_t=y_t, during_c=d_c, during_t=d_t)
