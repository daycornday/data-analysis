"""대조군이 이긴(또는 그렇게 보이는) 실험 결과를 읽을 때 쓰는 계산.

문서 docs/methods/control-wins.md 의 계산을 코드로 옮겼다.
두 비율의 차이를 검정하고 신뢰구간으로 결과를 세 갈래(실험군 승, 대조군 승, 판단 불가)로 나눈다.
기간이나 세그먼트로 나눠 볼 때는 같은 계산을 조각마다 하고, 홀름 보정 p값을 함께 붙인다.
"""
from collections import namedtuple
from math import sqrt

from scipy.stats import norm

from .multiple_testing import holm
from .power import mde_given_n
from .ztest_ttest import two_proportion_ztest

DiffResult = namedtuple("DiffResult", "rate0 rate1 diff z p_value ci_low ci_high verdict mde")

TREATMENT_WINS = "실험군 승"
CONTROL_WINS = "대조군 승"
INCONCLUSIVE = "판단 불가"


def verdict(ci_low, ci_high):
    """차이(실험군 - 대조군)의 신뢰구간 모양으로 결과를 세 갈래로 나눈다.

    구간 전체가 0보다 크면 실험군 승, 전체가 0보다 작으면 대조군 승, 0을 걸치면 판단 불가.
    """
    if ci_low > ci_high:
        raise ValueError("신뢰구간 하한이 상한보다 크다")
    if ci_low > 0:
        return TREATMENT_WINS
    if ci_high < 0:
        return CONTROL_WINS
    return INCONCLUSIVE


def diff_with_ci(x0, n0, x1, n1, alpha=0.05, power=0.8):
    """대조군(x0/n0)과 실험군(x1/n1) 전환율 차이를 검정하고 신뢰구간과 판정을 함께 돌려준다.

    검정은 합친 비율로 SE를 잡는 z 검정, 신뢰구간은 그룹별 비율로 SE를 잡는 Wald 구간이다.
    mde 는 이 표본(두 그룹 중 작은 쪽 인원)으로 검정력 power 를 낼 수 있는 최소 차이다.
    결과가 판단 불가일 때 "이 크기보다 작은 차이는 구분할 수 없었다"고 함께 보고하는 데 쓴다.
    """
    z, p = two_proportion_ztest(x0, n0, x1, n1, pooled=True)
    r0, r1 = x0 / n0, x1 / n1
    se = sqrt(r0 * (1 - r0) / n0 + r1 * (1 - r1) / n1)
    half = norm.ppf(1 - alpha / 2) * se
    d = r1 - r0
    mde = mde_given_n(r0, min(n0, n1), alpha=alpha, power=power)
    return DiffResult(r0, r1, d, z, p, d - half, d + half, verdict(d - half, d + half), mde)


def compare_slices(slices, alpha=0.05):
    """기간이나 세그먼트별로 diff_with_ci 를 돌리고 홀름 보정 p값을 붙인다.

    slices 는 {조각 이름: (x0, n0, x1, n1)} 이다.
    돌려주는 값은 {조각 이름: (DiffResult, 홀름 보정 p값)} 이고 입력 순서를 지킨다.
    조각을 여러 개 보는 것 자체가 다중 비교라서 보정 p값을 같이 본다.
    """
    if not slices:
        raise ValueError("조각이 하나 이상 있어야 한다")
    results = {name: diff_with_ci(*counts, alpha=alpha) for name, counts in slices.items()}
    _, adjusted = holm([r.p_value for r in results.values()], alpha=alpha)
    return {name: (r, a) for (name, r), a in zip(results.items(), adjusted)}
