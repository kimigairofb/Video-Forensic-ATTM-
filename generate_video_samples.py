"""
Script tự động tạo toàn bộ các biến thể mẫu cho 06 thực nghiệm Video Forensics
chỉ từ 01 tệp gốc quay điện thoại: samples/vid_orig.mp4
"""
import shutil
import struct
import subprocess
from pathlib import Path

SAMPLES = Path("samples")


def run_cmd(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def create_corrupt_nomoov(src_mp4: Path, dst_mp4: Path) -> None:
    """Cắt bỏ hoàn toàn hộp [moov], giữ nguyên [ftyp] và [mdat] để mô phỏng sập nguồn đột ngột."""
    data = src_mp4.read_bytes()
    out = bytearray()
    pos, n = 0, len(data)
    while pos + 8 <= n:
        size, btype = struct.unpack(">I4s", data[pos:pos + 8])
        if size == 1:
            size = struct.unpack(">Q", data[pos + 8:pos + 16])[0]
        elif size == 0:
            size = n - pos
        if btype != b"moov":
            out.extend(data[pos:pos + size])
        pos += size
    dst_mp4.write_bytes(out)


def main():
    orig = SAMPLES / "vid_orig.mp4"
    if not orig.exists():
        print("[!] Không tìm thấy samples/vid_orig.mp4. Hãy đặt clip gốc quay từ điện thoại vào thư mục samples/.")
        return

    # 1. TN 1: Đổi đuôi .mp4 -> .bin (Extension Spoofing)
    shutil.copy2(orig, SAMPLES / "vid_spoofed_ext.bin")
    print("[1/6] Đã tạo vid_spoofed_ext.bin")

    # 2. TN 2 & 4: Tái mã hóa toàn bộ 4 Mbps (Re-encoding đối chứng)
    run_cmd(["ffmpeg", "-y", "-v", "error", "-i", str(orig),
             "-c:v", "libx264", "-b:v", "4M", "-c:a", "aac", "-b:a", "128k",
             str(SAMPLES / "vid_reencode_4m.mp4")])
    print("[2/6] Đã tạo vid_reencode_4m.mp4")

    # 3. TN 4: Cắt xóa đoạn 2 giây (10s -> 12s) (Frame Deletion -> Spike + GOP co ngắn)
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(orig),
        "-filter_complex",
        "[0:v]trim=0:10,setpts=PTS-STARTPTS[v0];[0:a]atrim=0:10,asetpts=PTS-STARTPTS[a0];"
        "[0:v]trim=17,setpts=PTS-STARTPTS[v1];[0:a]atrim=17,asetpts=PTS-STARTPTS[a1];"
        "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "20", "-c:a", "aac",
        str(SAMPLES / "vid_cut_7s.mp4"),
    ])
    print("[3/6] Đã tạo vid_cut_7s.mp4")

    # 4. TN 4: Lặp đoạn tĩnh 2 giây (Frame Duplication -> Bitrate Drop)
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(orig),
        "-filter_complex",
        "[0:v]trim=0:20,setpts=PTS-STARTPTS[v0];"
        "[0:v]trim=20:20.04,loop=loop=60:size=1:start=0,setpts=PTS-STARTPTS[vdup];"
        "[0:v]trim=22,setpts=PTS-STARTPTS[v1];"
        "[v0][vdup][v1]concat=n=3:v=1:a=0[v]",
        "-map", "[v]", "-map", "0:a", "-shortest", "-c:v", "libx264", "-crf", "20", "-c:a", "copy",
        str(SAMPLES / "vid_dup_2s.mp4"),
    ])
    print("[4/6] Đã tạo vid_dup_2s.mp4")

    # 5. TN 5: Giả mạo nội khung (che/xóa vùng vật thể tại giây 10–13 bằng delogo/boxblur)
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(orig),
        "-vf", "delogo=x=1470:y=480:w=260:h=300:enable='between(t,18,24)'",
        "-c:v", "libx264", "-crf", "20", "-c:a", "copy",
        str(SAMPLES / "vid_intra_tampered.mp4"),
    ])
    print("[5/6] Đã tạo vid_intra_tampered.mp4")

    # 6. TN 6: Cắt bỏ hoàn toàn hộp [moov] (mô phỏng camera mất điện đột ngột)
    create_corrupt_nomoov(orig, SAMPLES / "vid_corrupt_nomoov.mp4")
    print("[6/6] Đã tạo vid_corrupt_nomoov.mp4")
    print("\n[OK] Hoàn tất sinh toàn bộ mẫu biến thể cho 06 thực nghiệm Video Forensics!")


if __name__ == "__main__":
    main()
