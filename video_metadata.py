"""
Thực nghiệm 2: Trích xuất, đối chiếu 07 nhóm Metadata đa luồng bằng ffprobe
và thử nghiệm giả mạo/xóa Metadata Video bằng ExifTool.
"""
import json
import shutil
import subprocess
from pathlib import Path

OUT_DIR = Path("output_tn2_metadata")


def extract_video_metadata(video_path: Path) -> dict:
    """Gọi ffprobe xuất toàn bộ thông số Container và từng Stream ở định dạng JSON."""
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe lỗi trên {video_path.name}: {res.stderr.strip()}")
    return json.loads(res.stdout)


def summarize_forensic_metadata(meta: dict) -> dict:
    """Rút trích 07 nhóm trường Metadata trọng tâm phục vụ phát hiện tái mã hóa."""
    fmt = meta.get("format", {})
    tags = fmt.get("tags", {})
    streams = meta.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    make = tags.get("com.apple.quicktime.make") or tags.get("make") or ""
    model = tags.get("com.apple.quicktime.model") or tags.get("model") or ""
    gps = tags.get("com.apple.quicktime.location.ISO6709") or tags.get("location") or "Bị xóa / Không có"
    return {
        "nb_streams": fmt.get("nb_streams"),
        "format_name": fmt.get("format_name"),
        "major_brand": tags.get("major_brand", "N/A"),
        "duration_sec": round(float(fmt.get("duration", 0) or 0), 3),
        "size_mb": round(int(fmt.get("size", 0) or 0) / (1024 * 1024), 2),
        "overall_bitrate_mbps": round(float(fmt.get("bit_rate", 0) or 0) / 1e6, 2),
        "video_codec": v_stream.get("codec_name"),
        "resolution": f"{v_stream.get('width')}x{v_stream.get('height')}",
        "fps": v_stream.get("r_frame_rate"),
        "has_b_frames": v_stream.get("has_b_frames"),
        "video_time_base": v_stream.get("time_base"),
        "audio_codec": a_stream.get("codec_name", "N/A"),
        "device_make_model": f"{make} {model}".strip() or "Bị xóa / Không có",
        "gps_location": gps,
        "encoder_tag": tags.get("encoder", "Không có (Quay trực tiếp)"),
        "creation_time": tags.get("creation_time", "N/A"),
    }


def spoof_video_metadata_exiftool(src_video: Path, dst_video: Path, fake_date: str = "2022:01:01 08:00:00") -> bool:
    """Dùng ExifTool giả mạo ngày quay (CreateDate/ModifyDate) để chứng minh Metadata dễ sửa."""
    shutil.copy2(src_video, dst_video)
    if shutil.which("exiftool") is None:
        print("[!] Không tìm thấy exiftool trong PATH — bỏ qua bước giả mạo bằng ExifTool.")
        return False
    cmd = [
        "exiftool", "-overwrite_original",
        f"-CreateDate={fake_date}",
        f"-ModifyDate={fake_date}",
        f"-MediaCreateDate={fake_date}",
        str(dst_video),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return res.returncode == 0


if __name__ == "__main__":
    OUT_DIR.mkdir(exist_ok=True)
    samples = Path("samples")
    targets = [
        samples / "vid_orig.mp4",
        samples / "vid_reencode_4m.mp4",
        samples / "vid_exif_spoofed.mp4",
    ]
    if (samples / "vid_orig.mp4").exists() and not (samples / "vid_exif_spoofed.mp4").exists():
        spoof_video_metadata_exiftool(samples / "vid_orig.mp4", samples / "vid_exif_spoofed.mp4")

    report = {}
    for p in targets:
        if p.exists():
            raw = extract_video_metadata(p)
            summary = summarize_forensic_metadata(raw)
            report[p.name] = summary
            print(f"\n=== METADATA: {p.name} ===")
            for k, v in summary.items():
                print(f"  {k:<22}: {v}")
    (OUT_DIR / "metadata_comparison.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[+] Đã lưu bảng đối chiếu tại: {OUT_DIR / 'metadata_comparison.json'}")
