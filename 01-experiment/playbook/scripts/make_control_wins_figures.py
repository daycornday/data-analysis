"""docs/methods/control-wins.md 에 들어가는 그림 2장을 만든다.

실행: python scripts/make_control_wins_figures.py  (출력: docs/assets/control-wins/*.png)
모든 값은 가상 시나리오다. 실제 서비스 데이터는 쓰지 않는다.
"""
import sys
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from playbook import compare_slices, diff_with_ci  # noqa: E402

OUT = ROOT / "docs" / "assets" / "control-wins"
OUT.mkdir(parents=True, exist_ok=True)

for font in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
    if any(font == f.name for f in matplotlib.font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = font
        break
plt.rcParams["axes.unicode_minus"] = False

RED, TEAL, GRAY, INK = "#d1495b", "#2a9d8f", "#9aa5b1", "#264653"
COLOR = {"대조군 승": RED, "실험군 승": TEAL, "판단 불가": GRAY}

EXAMPLE_A = (2_011, 20_113, 1_869, 19_887)
EXAMPLE_B = (500, 5_000, 470, 5_000)
WEEKS = {"1주차": (2_081, 21_000, 1_911, 21_000), "2주차": (2_115, 21_000, 2_116, 21_000)}
SEGMENTS = {"신규": (1_253, 11_929, 1_250, 11_946), "기존": (758, 8_184, 619, 7_941)}


def draw_rows(ax, rows, title):
    """rows: [(이름, DiffResult)] 위에서부터 그린다. 단위는 %p."""
    ys = np.arange(len(rows))[::-1]
    for y, (name, r) in zip(ys, rows):
        c = COLOR[r.verdict]
        ax.plot([r.ci_low * 100, r.ci_high * 100], [y, y], color=c, lw=3, solid_capstyle="butt")
        ax.plot(r.diff * 100, y, "o", color=c, ms=8)
        ax.text(max(r.ci_high * 100, 0) + 0.12, y, f"{r.verdict}  ({r.diff * 100:+.2f}%p, p = {r.p_value:.2g})",
                va="center", color=c, fontsize=9)
    ax.axvline(0, color=INK, lw=1)
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.set_yticks(ys)
    ax.set_yticklabels([name for name, _ in rows])
    ax.set_title(title, color=INK)
    ax.set_xlabel("실험군 - 대조군 전환율 차이 (%p), 선은 95% 신뢰구간")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def same_diff_two_sizes():
    a = diff_with_ci(*EXAMPLE_A)
    b = diff_with_ci(*EXAMPLE_B)
    fig, ax = plt.subplots(figsize=(8.5, 2.9))
    draw_rows(ax, [("A: 그룹당 약 2만 명", a), ("B: 그룹당 5천 명", b)],
              "같은 -0.60%p라도 표본이 작으면 구간이 0을 걸친다")
    ax.set_xlim(-2.2, 2.6)
    fig.tight_layout()
    fig.savefig(OUT / "01_same_diff_two_sizes.png", dpi=150)
    plt.close(fig)
    return a, b


def where_it_lost():
    weeks = [(k, v[0]) for k, v in compare_slices(WEEKS).items()]
    weeks.append(("14일 전체", diff_with_ci(*np.sum(list(WEEKS.values()), axis=0))))
    segs = [(k, v[0]) for k, v in compare_slices(SEGMENTS).items()]
    segs.append(("전체 (예시 A)", diff_with_ci(*EXAMPLE_A)))

    fig, axes = plt.subplots(1, 2, figsize=(12, 3.4))
    draw_rows(axes[0], weeks, "시간으로 나누기: 손해가 1주차에 몰려 있다")
    draw_rows(axes[1], segs, "세그먼트로 나누기: 손해가 기존 유저에 몰려 있다")
    axes[0].set_xlim(-1.8, 2.4)
    axes[1].set_xlim(-2.6, 2.4)
    fig.tight_layout()
    fig.savefig(OUT / "02_where_it_lost.png", dpi=150)
    plt.close(fig)
    return weeks, segs


if __name__ == "__main__":
    print(same_diff_two_sizes())
    print(where_it_lost())
    print("saved to", OUT)
