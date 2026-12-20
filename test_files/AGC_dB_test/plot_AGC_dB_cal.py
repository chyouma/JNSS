"""General idea:
Runs on the PC (not the ESP32). It reads AGC_dB_cal_data.csv (the agcCnt values recorded with AGC_dB_cal.py while the
B210 sent the sky at known levels) and makes AGC_dB_cal.png with three graphs:
    1. agcCnt over time in run 2
    2. the B210 TX gain over time in run 2 (same time axis)
    3. agcCnt against the TX gain, one point per step (the settled value: the last 10 s of the step),
       going up and coming back down, with a straight line fitted to the part where agcCnt reacts (TX gain >= 40 dB)
"""
#Imports
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

#Constants
HERE = Path(__file__).resolve().parent
CSV_FILE = HERE / "AGC_dB_cal_data.csv"
PNG_FILE = HERE / "AGC_dB_cal.png"
SETTLE_S = 10 # Only the last SETTLE_S seconds of a step are used as its settled value
FIT_FROM_GAIN = 40 # agcCnt does not react below this TX gain [dB]
SKY_GAIN_OFFSET = 20 # sky [dB] = TX gain - 20 dB (claude_chamber-tx's DEFAULT_SKY_GAIN_DB)

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894" # Categorical slots 1-3
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"


#Read the csv file
def read_rows():
    with open(CSV_FILE, newline="") as f:
        return list(csv.DictReader(f))


#The settled agcCnt of each step
def settled_steps(rows, run):
    """A line to find, for each step of a run, the TX gain and the agcCnt in the last SETTLE_S seconds of it.
    Steps are returned in order, as (step, TX gain, agcCnt)."""
    steps = {}
    for r in rows:
        if r["run"] == str(run) and r["step"] and r["agcCnt"]:
            steps.setdefault(int(r["step"]), []).append((float(r["unix_time"]), float(r["tx_gain_sky_db"]), int(r["agcCnt"])))
    out = []
    for step in sorted(steps):
        samples = steps[step]
        end = samples[-1][0]
        last = sorted(v for t, _, v in samples if t > end - SETTLE_S)
        out.append((step, samples[0][1], last[len(last) // 2])) # The median of the last SETTLE_S seconds
    return out


#Fit a straight line
def fit_line(points):
    """A line to fit agcCnt = a + b * gain with least squares. It returns a and b."""
    n = len(points)
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    b = sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x, _ in points)
    return my - b * mx, b


#Style one graph
def style(ax):
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(TEXT_2)
    ax.tick_params(colors=TEXT_2, labelcolor=TEXT_2)


#Make the graphs
def main():
    rows = read_rows()
    run2 = [r for r in rows if r["run"] == "2"]
    t0 = float(run2[0]["unix_time"])
    agc_t = [(float(r["unix_time"]) - t0) / 60 for r in run2 if r["agcCnt"]]
    agc_v = [int(r["agcCnt"]) for r in run2 if r["agcCnt"]]
    gain_t = [(float(r["unix_time"]) - t0) / 60 for r in run2]
    gain_v = [float(r["tx_gain_sky_db"]) if r["tx_gain_sky_db"] else float("nan") for r in run2]

    steps = settled_steps(rows, 2)
    top = max(range(len(steps)), key=lambda i: steps[i][1]) # The step with the highest gain: the turn
    up = [(g, v) for _, g, v in steps[1:top + 1]] # Step 1 is the 60 s baseline, before the sweep
    down = [(g, v) for _, g, v in steps[top + 1:-1]] # The last step is the baseline again
    run1 = [(g, v) for _, g, v in settled_steps(rows, 1)]
    a, b = fit_line([p for p in up + down if p[0] >= FIT_FROM_GAIN])

    plt.rcParams.update({"font.size": 10, "text.color": TEXT, "axes.labelcolor": TEXT})
    fig = plt.figure(figsize=(11, 7.5), facecolor="white")
    grid = fig.add_gridspec(2, 2, height_ratios=[2, 1], width_ratios=[1.25, 1], hspace=0.35, wspace=0.25)
    ax_agc = fig.add_subplot(grid[0, 0])
    ax_gain = fig.add_subplot(grid[1, 0], sharex=ax_agc)
    ax_fit = fig.add_subplot(grid[:, 1])

    #1. agcCnt over time
    ax_agc.step(agc_t, agc_v, where="post", color=BLUE, linewidth=2)
    ax_agc.set_title("agcCnt over time (run 2)", loc="left", fontweight="bold")
    ax_agc.set_ylabel("agcCnt")
    plt.setp(ax_agc.get_xticklabels(), visible=False)
    style(ax_agc)

    #2. TX gain over time
    ax_gain.step(gain_t, gain_v, where="post", color=TEXT_2, linewidth=2)
    ax_gain.set_title("B210 sky TX gain (interferer at its lowest)", loc="left", fontweight="bold")
    ax_gain.set_ylabel("TX gain [dB]")
    ax_gain.set_xlabel("Time [min]")
    style(ax_gain)

    #3. agcCnt against TX gain
    xs = [FIT_FROM_GAIN, max(g for g, _ in up)]
    ax_fit.plot(xs, [a + b * x for x in xs], color=TEXT_2, linewidth=1.5, linestyle="--", zorder=1)
    ax_fit.plot(*zip(*run1), linestyle="none", marker="s", markersize=7, color=AQUA,
                markeredgecolor="white", markeredgewidth=1.5, label="Run 1 (stopped at 45 dB)", zorder=2)
    ax_fit.plot(*zip(*up), marker="o", markersize=8, color=BLUE, linewidth=2,
                markeredgecolor="white", markeredgewidth=1.5, label="Run 2, going up", zorder=3)
    ax_fit.plot(*zip(*down), marker="D", markersize=8, color=ORANGE, linewidth=2,
                markeredgecolor="white", markeredgewidth=1.5, label="Run 2, coming down", zorder=4)
    ax_fit.annotate("Fit: %.1f counts/dB\n= %.4f dB per count" % (b, -1 / b), xy=(52, a + b * 52),
                    xytext=(3, 4300), color=TEXT, fontsize=10,
                    arrowprops=dict(arrowstyle="-", color=TEXT_2, linewidth=1))
    ax_fit.axvspan(min(g for g, _ in run1), FIT_FROM_GAIN, color="#f2f2f2", zorder=0)
    ax_fit.text(FIT_FROM_GAIN - 1, 5950, "No reaction below 40 dB", ha="right", va="top", color=TEXT_2, fontsize=9)
    ax_fit.set_title("agcCnt against TX gain (settled value per step)", loc="left", fontweight="bold")
    ax_fit.set_xlabel("Sky TX gain [dB]   (sky level = gain − %d dB)" % SKY_GAIN_OFFSET)
    ax_fit.set_ylabel("agcCnt")
    ax_fit.legend(frameon=False, loc="lower left", labelcolor=TEXT)
    style(ax_fit)

    fig.suptitle("u-blox AGC calibration with the B210 (2026-12-01)", x=0.07, ha="left", fontsize=13, fontweight="bold")
    fig.text(0.07, 0.0, "agcCnt only changes in steps of 146 counts (≈1.5 dB) and reacts 5–20 s after a change. "
             "Data: AGC_dB_cal_data.csv", color=TEXT_2, fontsize=9)
    fig.savefig(PNG_FILE, dpi=150, bbox_inches="tight")
    print("Saved", PNG_FILE, "- fit %.1f counts/dB (%.4f dB per count)" % (b, -1 / b))


if __name__ == "__main__":
    main()
