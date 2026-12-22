"""
Thực nghiệm 4 (Phần 2): Vẽ đồ thị Bitrate chuẩn hóa (0,03s), tự động khoanh vùng
đỉnh Bitrate Spike (Frame Deletion) và đáy Bitrate Drop (Frame Duplication).
"""
import csv
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

OUT_ROOT = Path("output_tn4_bitrate_gop")


def plot_bitrate_timeline(folder: Path, spike_thresh: float = 4.5, drop_thresh: float = 0.25) -> None:
    csv_path = folder / "bitrate_series.csv"
    if not csv_path.exists():
        return
    times, norms = [], []
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            times.append(float(row["start(s)"]))
            norms.append(float(row["bitrate_norm"]))
    times, norms = np.array(times), np.array(norms)

    fig, ax = plt.subplots(figsize=(12, 4.2), dpi=150)
    ax.plot(times, norms, color="#1D4ED8", lw=1.0, label="Bitrate chuẩn hóa (0,03s)")
    ax.axhline(1.0, color="#64748B", ls="--", lw=1.1, label="Mean = 1.00")

    spikes = np.where(norms >= spike_thresh)[0]
    if len(spikes) > 0:
        top_i = spikes[np.argmax(norms[spikes])]
        ax.scatter(times[top_i], norms[top_i], color="#DC2626", s=60, zorder=5)
        ax.annotate(f"Spike: {norms[top_i]:.2f}x @ {times[top_i]:.2f}s",
                    xy=(times[top_i], norms[top_i]),
                    xytext=(times[top_i] + 0.8, norms[top_i] * 0.9),
                    arrowprops=dict(arrowstyle="->", color="#DC2626"), color="#DC2626", fontweight="bold")

    drops = np.where(norms <= drop_thresh)[0]
    if len(drops) >= 15:  # Ít nhất ~0.45s liên tục tụt đáy
        mid = drops[len(drops) // 2]
        ax.axvspan(times[drops[0]], times[drops[-1]], color="#F59E0B", alpha=0.22, label="Vùng Bitrate Drop")
        ax.text(times[mid], drop_thresh + 0.3, f"Drop @ {times[drops[0]]:.1f}s–{times[drops[-1]]:.1f}s",
                ha="center", color="#B45309", fontweight="bold")

    ax.set_title(f"Đồ thị Bitrate chuẩn hóa theo thời gian — {folder.name}", fontweight="bold")
    ax.set_xlabel("Thời gian (giây)")
    ax.set_ylabel("Bitrate chuẩn hóa (so với Mean)")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper right")
    plt.tight_layout()
    out_img = folder / "bitrate_plot.png"
    plt.savefig(out_img, dpi=150)
    plt.close()
    print(f"[+] Đã xuất đồ thị: {out_img}")


if __name__ == "__main__":
    if OUT_ROOT.exists():
        for sub in sorted(OUT_ROOT.iterdir()):
            if sub.is_dir():
                plot_bitrate_timeline(sub)
