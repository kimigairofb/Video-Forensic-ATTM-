"""
Thực nghiệm 4 (Phần 1): Trích xuất dữ liệu mức khung hình (ffprobe),
tính Bitrate chuẩn hóa theo phân đoạn 0,03s và xây dựng bảng chuỗi GOP (gop_series.csv).
"""
import csv
import json
import math
import subprocess
from pathlib import Path

OUT_ROOT = Path("output_tn4_bitrate_gop")


def run_ffprobe_frames(video_path: Path) -> tuple[float, float, list[dict]]:
    cmd_fmt = ["ffprobe", "-v", "error", "-show_format", "-of", "json", str(video_path)]
    fmt = json.loads(subprocess.run(cmd_fmt, capture_output=True, text=True, check=True).stdout)["format"]
    duration = float(fmt.get("duration", 0) or 0)
    overall_br = float(fmt.get("bit_rate", 0) or 0)

    cmd_fr = [
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_frames",
        "-show_entries", "frame=best_effort_timestamp_time,pkt_dts_time,pkt_duration_time,pkt_size,pict_type,key_frame",
        "-of", "json", str(video_path),
    ]
    raw_frames = json.loads(subprocess.run(cmd_fr, capture_output=True, text=True, check=True).stdout).get("frames", [])
    frames = []
    for f in raw_frames:
        t = f.get("best_effort_timestamp_time") or f.get("pkt_dts_time")
        if t is None:
            continue
        frames.append({
            "time": float(t),
            "dur": float(f.get("pkt_duration_time") or 0.0333),
            "size": int(f.get("pkt_size") or 0),
            "type": f.get("pict_type", "?"),
            "is_key": int(f.get("key_frame") or 0) == 1 or f.get("pict_type") == "I",
        })
    return duration, overall_br, frames


def accumulate_bits_by_segment(frames: list[dict], duration: float,
                               segment_duration: float = 0.03,
                               overall_bitrate: float = 0.0) -> list[dict]:
    """Phân bổ bit theo phân đoạn 0,03s có xử lý chồng lấn thời gian khung hình."""
    seg_count = int(math.ceil(duration / segment_duration))
    seg_bits = [0.0] * seg_count
    for fr in frames:
        c_start = max(0.0, fr["time"])
        c_end = min(duration, fr["time"] + fr["dur"])
        c_dur = c_end - c_start
        if c_dur <= 0:
            continue
        u_bits = fr["size"] * 8.0
        first_seg = int(c_start // segment_duration)
        last_seg = min(seg_count - 1, int(c_end // segment_duration))
        if first_seg == last_seg:
            seg_bits[first_seg] += u_bits
        else:
            for s_idx in range(first_seg, last_seg + 1):
                s_start, s_end = s_idx * segment_duration, (s_idx + 1) * segment_duration
                overlap = min(c_end, s_end) - max(c_start, s_start)
                if overlap > 0:
                    seg_bits[s_idx] += u_bits * (overlap / c_dur)
    mean_bps = overall_bitrate if overall_bitrate > 0 else (sum(seg_bits) / max(duration, 1e-6))
    rows = []
    for i, bits in enumerate(seg_bits):
        t0, t1 = i * segment_duration, min(duration, (i + 1) * segment_duration)
        br_bps = bits / (t1 - t0) if (t1 - t0) > 0 else 0.0
        rows.append({
            "segment": i + 1,
            "start(s)": round(t0, 3),
            "end(s)": round(t1, 3),
            "bitrate(kbps)": round(br_bps / 1000.0, 2),
            "bitrate_norm": round(br_bps / mean_bps, 3) if mean_bps > 0 else 0.0,
        })
    return rows


def build_gop_series(frames: list[dict]) -> list[dict]:
    """Phân tách chuỗi GOP từ danh sách khung hình và thống kê I/P/B + thời lượng GOP."""
    frames = sorted(frames, key=lambda x: x["time"])
    gops, start_idx, prev_key_time = [], 0, None
    n = len(frames)
    for idx in range(1, n + 1):
        if idx == n or frames[idx]["is_key"]:
            seg = frames[start_idx:idx]
            t_start, t_end = seg[0]["time"], seg[-1]["time"] + seg[-1]["dur"]
            gop_dur = max(1e-6, t_end - t_start)
            total_bits = sum(f["size"] for f in seg) * 8.0
            kf_int = round(t_start - prev_key_time, 3) if prev_key_time is not None else ""
            gops.append({
                "gop": len(gops) + 1,
                "start(s)": round(t_start, 3),
                "end(s)": round(t_end, 3),
                "duration(s)": round(gop_dur, 3),
                "frames": len(seg),
                "i_frames": sum(1 for f in seg if f["type"] == "I"),
                "p_frames": sum(1 for f in seg if f["type"] == "P"),
                "b_frames": sum(1 for f in seg if f["type"] == "B"),
                "bitrate(kbps)": round((total_bits / gop_dur) / 1000.0, 2),
                "keyframe_interval(s)": kf_int,
            })
            prev_key_time = t_start
            start_idx = idx
    return gops


def process_video(video_path: Path, segment_duration: float = 0.03) -> Path:
    out_dir = OUT_ROOT / video_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    dur, overall_br, frames = run_ffprobe_frames(video_path)
    br_rows = accumulate_bits_by_segment(frames, dur, segment_duration, overall_br)
    gop_rows = build_gop_series(frames)

    with open(out_dir / "bitrate_series.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(br_rows[0].keys()))
        w.writeheader(); w.writerows(br_rows)
    with open(out_dir / "gop_series.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(gop_rows[0].keys()))
        w.writeheader(); w.writerows(gop_rows)
    print(f"[+] Đã trích xuất {video_path.name}: {len(br_rows)} segments, {len(gop_rows)} GOPs -> {out_dir}")
    return out_dir


if __name__ == "__main__":
    samples = Path("samples")
    for name in ["vid_orig.mp4", "vid_cut_7s.mp4", "vid_dup_2s.mp4", "vid_reencode_4m.mp4"]:
        p = samples / name
        if p.exists():
            process_video(p, segment_duration=0.03)
