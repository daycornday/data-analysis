"""docs/methods/cuped.md 에 들어가는 그림 2장을 만든다.

실행: python scripts/make_cuped_figures.py  (출력: docs/assets/cuped/*.png)
모든 값은 가상 시나리오다. 실제 서비스 데이터는 쓰지 않는다.
"""
import sys
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from playbook import cuped_test, plain_test, simulate_pre_post, variance_left  # noqa: E402

OUT = ROOT / "docs" / "assets" / "cuped"
OUT.mkdir(parents=True, exist_ok=True)

for font in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
    if any(font == f.name for f in matplotlib.font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = font
        break
plt.rcParams["axes.unicode_minus"] = False

RED, TEAL, GRAY, INK = "#d1495b", "#2a9d8f", "#9aa5b1", "#264653"
N, LIFT = 5_000, 0.03
TRUE = np.exp(2.85 + 0.75**2 / 2) * LIFT


def fig_rho():
    rho = np.linspace(0, 0.95, 200)
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(rho, variance_left(rho) * 100, color=INK, lw=2.5)
    for r in (0.3, 0.5, 0.7, 0.9):
        v = float(variance_left(r)) * 100
        ax.scatter([r], [v], color=TEAL, zorder=3)
        ax.annotate(f"ρ {r}\n{v:.0f}%", (r, v), textcoords="offset points", xytext=(8, 6), fontsize=10, color=INK)
    ax.axhline(50, color=GRAY, lw=1, ls="--")
    ax.text(0.02, 52, "표본 절반", color=GRAY, fontsize=9)
    ax.set_xlabel("실험 전 지표와 실험 기간 지표의 상관 ρ")
    ax.set_ylabel("남는 분산 = 필요한 표본 (%)")
    ax.set_title("상관이 0.5를 넘어야 아끼는 양이 눈에 띈다", loc="left", fontsize=12, color=INK)
    ax.set_ylim(0, 105)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "01_rho_vs_variance.png", dpi=150)
    plt.close(fig)


def fig_estimates(reps=2_000):
    plain, cuped, during = [], [], []
    for i in range(reps):
        d = simulate_pre_post(N, LIFT, seed=100_000 + i)
        plain.append(plain_test(d["y_c"], d["y_t"]).diff)
        cuped.append(cuped_test(d["y_c"], d["x_c"], d["y_t"], d["x_t"]).diff)
        during.append(cuped_test(d["y_c"], d["during_c"], d["y_t"], d["during_t"]).diff)
    bins = np.linspace(-1.2, 2.6, 48)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharex=True)
    ax = axes[0]
    ax.hist(plain, bins=bins, color=GRAY, alpha=0.6, label=f"보정 없음 (표준편차 {np.std(plain, ddof=1):.2f})")
    ax.hist(cuped, bins=bins, histtype="step", color=TEAL, lw=2.2, label=f"CUPED (표준편차 {np.std(cuped, ddof=1):.2f})")
    ax.set_title("실험 전 지표로 보정: 중심은 그대로, 폭만 좁다", loc="left", fontsize=11, color=INK)
    ax.set_ylabel(f"횟수 ({reps:,}번 반복)")
    ax = axes[1]
    ax.hist(during, bins=bins, color=RED, alpha=0.8, label=f"추정치 평균 {np.mean(during):.2f}")
    ax.set_title("실험 기간 중 지표로 보정: 효과가 지워진다", loc="left", fontsize=11, color=INK)
    for ax, legend_loc in zip(axes, ("upper left", "upper right")):
        top = ax.get_ylim()[1] * 1.15
        ax.set_ylim(0, top)
        ax.axvline(TRUE, color=INK, lw=1.5, ls="--")
        ax.text(TRUE + 0.05, top * 0.98, f"진짜 효과 {TRUE:.2f}", color=INK, fontsize=9, va="top")
        ax.set_xlabel("실험군 - 대조군 차이 추정치 (천 원)")
        ax.legend(frameon=False, fontsize=9, loc=legend_loc, bbox_to_anchor=(0, 0, 1, 0.82))
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "02_estimates_three_ways.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    fig_rho()
    fig_estimates()
    print("saved:", *sorted(p.name for p in OUT.glob("*.png")))
