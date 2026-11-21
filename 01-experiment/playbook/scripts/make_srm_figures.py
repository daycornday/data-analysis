"""docs/methods/srm.md 에 들어가는 그림 3장을 만든다.

실행: python scripts/make_srm_figures.py  (출력: docs/assets/srm/*.png)
모든 값은 가상 시나리오다. 실제 서비스 데이터는 쓰지 않는다.
"""
import sys
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from playbook import cumulative_srm_pvalues, srm_test  # noqa: E402

OUT = ROOT / "docs" / "assets" / "srm"
OUT.mkdir(parents=True, exist_ok=True)

for font in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
    if any(font == f.name for f in matplotlib.font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = font
        break
plt.rcParams["axes.unicode_minus"] = False

RED, TEAL, GRAY, INK = "#d1495b", "#2a9d8f", "#9aa5b1", "#264653"


def plain_log_labels(axis, values):
    """로그 축 눈금을 1e-4 같은 일반 글자로 쓴다. 한글 폰트에서 수식 마이너스가 깨져서다."""
    axis.set_ticks(values)
    axis.set_ticklabels([f"{v:g}" if v >= 1e-3 else f"1e-{round(-np.log10(v))}" for v in values])
    axis.set_minor_formatter(matplotlib.ticker.NullFormatter())


def same_share_bigger_n():
    """실험군 비율 49.4%를 그대로 두고 전체 인원만 늘리면 p값이 얼마나 빨리 작아지나."""
    totals = np.logspace(3, np.log10(6e5), 60)
    p = [srm_test([round(t * 0.506), t - round(t * 0.506)]).p_value for t in totals]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(totals, p, color=INK)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.axhline(0.05, color=GRAY, ls="--")
    ax.axhline(0.0005, color=RED, ls="--")
    ax.text(1_100, 0.05 * 1.6, "p = 0.05", color=GRAY)
    ax.text(1_100, 0.0005 * 1.6, "판정선 p = 0.0005", color=RED)
    for t, offset, align in ((10_000, (10, 6), "left"), (100_000, (-10, -16), "right")):
        pt = srm_test([round(t * 0.506), t - round(t * 0.506)]).p_value
        ax.plot(t, pt, "o", color=TEAL)
        ax.annotate(f"{t:,}명, p = {pt:.2g}", (t, pt), textcoords="offset points", xytext=offset,
                    ha=align, color=TEAL)
    ax.set_xlim(800, 7e5)
    ax.set_ylim(1e-10, 2)
    plain_log_labels(ax.yaxis, [1, 1e-2, 1e-4, 1e-6, 1e-8, 1e-10])
    ax.xaxis.set_ticks([1e3, 1e4, 1e5])
    ax.xaxis.set_ticklabels(["1,000", "10,000", "100,000"])
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_title("같은 50.6 : 49.4라도 인원이 많아지면 우연으로 보기 어렵다")
    ax.set_xlabel("전체 인원 (로그 축)")
    ax.set_ylabel("SRM p값 (로그 축)")
    fig.tight_layout()
    fig.savefig(OUT / "01_share_vs_n.png", dpi=150)
    plt.close(fig)


def dropout_bias(seed=1, n=200_000):
    """효과 0인 실험에서 실험군의 가벼운 유저 20%가 로그 전에 빠지면 무엇이 달라지나."""
    rng = np.random.default_rng(seed)
    arm = rng.integers(0, 2, n)
    light = rng.random(n) < 0.3
    conv = rng.random(n) < np.where(light, 0.02, 0.08)
    logged = ~((arm == 1) & light & (rng.random(n) < 0.2))

    rows = {}
    for name, mask in (("배정된 전원", np.ones(n, bool)), ("로그에 남은 사람", logged)):
        share, rate = [], []
        for g in (0, 1):
            m = mask & (arm == g)
            share.append((m & light).sum() / m.sum())
            rate.append((m & conv).sum() / m.sum())
        rows[name] = (share, rate)

    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.9))
    x = np.arange(2)
    w = 0.36
    for ax, idx, title, fmt in (
        (axes[0], 0, "가벼운 유저 비중", "{:.1%}"),
        (axes[1], 1, "전환율", "{:.2%}"),
    ):
        for j, (name, color) in enumerate((("대조군", GRAY), ("실험군", TEAL))):
            vals = [rows[k][idx][j] for k in rows]
            bars = ax.bar(x + (j - 0.5) * w, vals, w, color=color, label=name)
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, v, fmt.format(v), ha="center", va="bottom", fontsize=9, color=INK)
        ax.set_xticks(x)
        ax.set_xticklabels(list(rows))
        ax.set_title(title)
        ax.set_yticks([])
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        top = max(max(rows[k][idx]) for k in rows)
        ax.set_ylim(0, top * 1.18)
    axes[0].legend(frameon=False, loc="upper right")
    fig.suptitle("처치 효과는 0인데, 로그 기준으로 보면 실험군 구성이 바뀌어 전환율이 올라 보인다", color=INK)
    fig.tight_layout()
    fig.savefig(OUT / "02_dropout_bias.png", dpi=150)
    plt.close(fig)
    return rows


def daily_drift():
    """5일째부터 실험군이 하루 3%씩 덜 들어오는 경우. 하루 비율과 누적 p값을 같이 본다."""
    daily = np.array([[5_000, 5_000]] * 4 + [[5_000, 4_850]] * 10)
    days = np.arange(1, len(daily) + 1)
    share = daily[:, 1] / daily.sum(axis=1)
    p = cumulative_srm_pvalues(daily)
    first = int(days[np.argmax(p < 0.0005)])

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.9))
    axes[0].plot(days, share, "o-", color=INK)
    axes[0].axhline(0.5, color=GRAY, ls="--")
    axes[0].axvline(4.5, color=RED, ls=":")
    axes[0].text(4.7, 0.5005, "설정 변경", color=RED)
    axes[0].set_ylim(0.488, 0.503)
    axes[0].set_title("그날 들어온 인원 중 실험군 비율")
    axes[0].set_xlabel("실험 일차")

    axes[1].plot(days, p, "o-", color=TEAL)
    axes[1].set_yscale("log")
    axes[1].set_ylim(2e-5, 2)
    plain_log_labels(axes[1].yaxis, [1, 1e-1, 1e-2, 1e-3, 1e-4])
    axes[1].axhline(0.0005, color=RED, ls="--")
    axes[1].axvline(4.5, color=RED, ls=":")
    axes[1].annotate(f"{first}일째에 판정선 통과", (first, p[first - 1]), textcoords="offset points",
                     xytext=(-150, 14), color=INK)
    axes[1].set_title("누적 인원으로 계산한 SRM p값")
    axes[1].set_xlabel("실험 일차")
    for ax in axes:
        ax.set_xticks(days)
    fig.suptitle("하루 비율은 5일째부터 바로 어긋나지만, 누적 검정은 한참 뒤에 잡는다", color=INK)
    fig.tight_layout()
    fig.savefig(OUT / "03_daily_drift.png", dpi=150)
    plt.close(fig)
    return first, p


if __name__ == "__main__":
    same_share_bigger_n()
    print("dropout", dropout_bias())
    print("daily drift first flagged day, p", daily_drift())
    print("saved to", OUT)
