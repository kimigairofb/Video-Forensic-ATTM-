"""
Thực nghiệm 5: Phát hiện giả mạo Nội khung (ELA + ORB trên I-frame trích xuất)
kết hợp kiểm tra độ lệch thời lượng & phổ Spectrogram luồng Âm thanh tách từ MP4.
"""
import json
import subprocess
from pathlib import Path
import cv2
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal
from scipy.io import wavfile

OUT_DIR = Path("output_tn5_intra_audio")


def extract_frame_at_time(video_path: Path, time_sec: float, out_jpg: Path) -> Path:
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", str(time_sec), "-i", str(video_path),
           "-frames:v", "1", "-q:v", "2", str(out_jpg)]
    subprocess.run(cmd, check=True)
    return out_jpg


def compute_ela_and_orb(frame_path: Path, out_prefix: Path, quality: int = 85) -> dict:
    orig = cv2.imread(str(frame_path))
    ok, buf = cv2.imencode(".jpg", orig, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    recomp = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    diff = cv2.absdiff(orig, recomp)
    scale = 255.0 / max(float(np.max(diff)), 1.0)
    ela_map = np.clip(diff.astype(np.float32) * scale, 0, 255).astype(np.uint8)

    gray = cv2.cvtColor(orig, cv2.COLOR_BGR2GRAY)
    orb = cv2.ORB_create(nfeatures=3000)
    kps, desc = orb.detectAndCompute(gray, None)
    vis_orb = cv2.cvtColor(orig, cv2.COLOR_BGR2RGB)
    inliers_cnt = 0
    if desc is not None and len(kps) > 10:
        bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        matches = bf.knnMatch(desc, desc, k=3)
        p1s, p2s, seen = [], [], set()
        for grp in matches:
            if len(grp) < 3:
                continue
            m1, m2 = grp[1], grp[2]
            if m1.distance < 0.75 * m2.distance and m1.distance < 42:
                pair = (min(m1.queryIdx, m1.trainIdx), max(m1.queryIdx, m1.trainIdx))
                pt1, pt2 = kps[m1.queryIdx].pt, kps[m1.trainIdx].pt
                if pair not in seen and np.hypot(pt1[0] - pt2[0], pt1[1] - pt2[1]) >= 35:
                    seen.add(pair); p1s.append(pt1); p2s.append(pt2)
        if len(p1s) >= 6:
            _, mask = cv2.findHomography(np.float32(p1s).reshape(-1, 1, 2),
                                         np.float32(p2s).reshape(-1, 1, 2), cv2.RANSAC, 5.0)
            if mask is not None:
                for a, b, ok_m in zip(p1s, p2s, mask.ravel()):
                    if ok_m == 1:
                        cv2.line(vis_orb, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), (255, 255, 0), 2)
                        inliers_cnt += 1

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5), dpi=150)
    axes[0].imshow(cv2.cvtColor(orig, cv2.COLOR_BGR2RGB)); axes[0].set_title("Khung hình trích xuất"); axes[0].axis("off")
    axes[1].imshow(cv2.cvtColor(ela_map, cv2.COLOR_BGR2RGB)); axes[1].set_title(f"Bản đồ ELA (Q={quality})"); axes[1].axis("off")
    axes[2].imshow(vis_orb); axes[2].set_title(f"ORB+RANSAC ({inliers_cnt} inliers)"); axes[2].axis("off")
    plt.tight_layout()
    plt.savefig(f"{out_prefix}_intra_compare.png", dpi=150)
    plt.close()
    return {"mean_ela": round(float(np.mean(ela_map)), 2), "orb_inliers": inliers_cnt}


def check_av_sync_and_spectrogram(video_path: Path, out_img: Path) -> dict:
    """Đo độ lệch thời lượng Video vs Audio bằng ffprobe và vẽ Spectrogram nền 4–12 kHz."""
    cmd = ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video_path)]
    streams = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout).get("streams", [])
    v_dur = next((float(s.get("duration", 0)) for s in streams if s.get("codec_type") == "video"), 0.0)
    a_dur = next((float(s.get("duration", 0)) for s in streams if s.get("codec_type") == "audio"), 0.0)
    desync = round(abs(v_dur - a_dur), 4)

    wav_tmp = OUT_DIR / f"{video_path.stem}_audio.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "44100", str(wav_tmp)], check=True)
    sr, y = wavfile.read(wav_tmp)
    y = y.astype(np.float64) / (np.max(np.abs(y)) + 1e-9)
    f, t, Z = signal.stft(y, fs=sr, window="hann", nperseg=1024, noverlap=768)
    S_db = 20 * np.log10(np.abs(Z) + 1e-8)
    hf_floor = np.median(S_db[(f >= 4000) & (f <= 12000), :], axis=0)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 6), dpi=150, sharex=True)
    ax1.pcolormesh(t, f / 1000.0, S_db, shading="gouraud", cmap="magma", vmin=-85, vmax=-10)
    ax1.set_ylabel("Tần số (kHz)"); ax1.set_title(f"Spectrogram luồng Audio tách từ {video_path.name} (|Dur_V - Dur_A| = {desync}s)")
    ax2.plot(t, hf_floor, color="#DC2626", lw=1.2)
    ax2.set_ylabel("Năng lượng nền 4–12 kHz (dB)"); ax2.set_xlabel("Thời gian (giây)"); ax2.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(out_img, dpi=150)
    plt.close()
    return {"video_dur": round(v_dur, 3), "audio_dur": round(a_dur, 3), "desync_sec": desync}


if __name__ == "__main__":
    OUT_DIR.mkdir(exist_ok=True)
    samples = Path("samples")
    for name in ["vid_orig.mp4", "vid_intra_tampered.mp4", "vid_cut_7s.mp4"]:
        p = samples / name
        if p.exists():
            jpg = extract_frame_at_time(p, 20.0, OUT_DIR / f"{p.stem}_f20s.jpg")
            intra_res = compute_ela_and_orb(jpg, OUT_DIR / p.stem)
            av_res = check_av_sync_and_spectrogram(p, OUT_DIR / f"{p.stem}_audio_spec.png")
            print(f"[{p.name}] Intra={intra_res} | AV_Sync={av_res}")
