"""SRM(Sample Ratio Mismatch, 샘플 비율 불일치) 점검.

문서 docs/methods/srm.md 의 계산을 코드로 옮겼다.
설계한 배정 비율과 실제로 들어온 인원 비율을 카이제곱 적합도 검정으로 비교한다.
판정선 기본값은 0.0005다. 모든 실험에서 매일 돌리는 점검이라 거짓 경보를 줄이려고 엄격하게 둔다.
"""
from collections import namedtuple

import numpy as np
from scipy.stats import chi2

SRMResult = namedtuple("SRMResult", "chi2 p_value expected observed_share flagged")

DEFAULT_ALPHA = 0.0005


def _ratios(ratios, k):
    if ratios is None:
        return np.full(k, 1.0 / k)
    r = np.asarray(ratios, dtype=float)
    if r.shape != (k,):
        raise ValueError("설계 비율은 그룹 수만큼 있어야 한다")
    if np.any(r <= 0):
        raise ValueError("설계 비율은 모두 0보다 커야 한다")
    return r / r.sum()


def srm_test(observed, ratios=None, alpha=DEFAULT_ALPHA):
    """그룹별 인원 observed 가 설계 비율 ratios 와 다른지 검정한다.

    ratios 를 비우면 균등 배정(50:50, 33:33:33 …)으로 본다. 합이 1이 아니어도 된다(90, 10 처럼).
    chi² = Σ (O - E)² / E, 자유도는 그룹 수 - 1.
    flagged 는 p_value < alpha 일 때 True 다.
    """
    obs = np.asarray(observed, dtype=float)
    if obs.ndim != 1 or len(obs) < 2:
        raise ValueError("그룹이 두 개 이상 있어야 한다")
    if np.any(obs < 0) or obs.sum() <= 0:
        raise ValueError("인원은 0 이상이고 합이 0보다 커야 한다")
    expected = obs.sum() * _ratios(ratios, len(obs))
    stat = float(((obs - expected) ** 2 / expected).sum())
    p = float(chi2.sf(stat, len(obs) - 1))
    return SRMResult(stat, p, expected, obs / obs.sum(), p < alpha)


def srm_by_segment(segments, ratios=None, alpha=DEFAULT_ALPHA):
    """세그먼트(플랫폼, 날짜, 앱 버전 …)별로 srm_test 를 다시 돌린다.

    segments 는 {세그먼트 이름: 그룹별 인원} 이다. 전체 결과는 "전체" 키로 함께 돌려준다.
    여러 세그먼트를 보는 것 자체가 다중 비교라서, 판정선은 전체와 같은 엄격한 값을 그대로 쓴다.
    """
    if not segments:
        raise ValueError("세그먼트가 하나 이상 있어야 한다")
    rows = {name: np.asarray(counts, dtype=float) for name, counts in segments.items()}
    widths = {len(v) for v in rows.values()}
    if len(widths) != 1:
        raise ValueError("세그먼트마다 그룹 수가 같아야 한다")
    out = {name: srm_test(counts, ratios, alpha) for name, counts in rows.items()}
    out["전체"] = srm_test(np.sum(list(rows.values()), axis=0), ratios, alpha)
    return out


def cumulative_srm_pvalues(daily_counts, ratios=None):
    """날짜별 신규 인원(행: 날짜, 열: 그룹)을 누적하면서 매일의 SRM p값을 돌려준다.

    대시보드에서 매일 보는 숫자와 같은 계산이다. 어느 날부터 어긋나기 시작했는지 찾을 때 쓴다.
    """
    daily = np.asarray(daily_counts, dtype=float)
    if daily.ndim != 2 or daily.shape[1] < 2:
        raise ValueError("행은 날짜, 열은 그룹인 2차원 표여야 한다")
    cum = daily.cumsum(axis=0)
    r = _ratios(ratios, daily.shape[1])
    expected = cum.sum(axis=1, keepdims=True) * r
    with np.errstate(invalid="ignore", divide="ignore"):
        stat = np.where(expected > 0, (cum - expected) ** 2 / expected, 0.0).sum(axis=1)
    return chi2.sf(stat, daily.shape[1] - 1)
