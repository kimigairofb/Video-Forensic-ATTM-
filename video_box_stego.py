"""
Thực nghiệm 3: Giấu tin mật / mã bản quyền vào hộp đệm [free] của MP4
(VLC vẫn phát bình thường) và viết hàm Python giải phẫu đệ quy cây Box phát hiện + trích xuất.
"""
import math
import struct
from collections import Counter
from pathlib import Path

CONTAINER_BOXES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"udta"}
STEGO_MAGIC = b"VIDSTEGO:"


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    total = len(data)
    return -sum((c / total) * math.log2(c / total) for c in counts.values())


def embed_in_free_box(src_mp4: Path, dst_mp4: Path, secret_text: str) -> dict:
    """
    Chèn một hộp [free] hợp lệ theo chuẩn ISO BMFF vào cuối tệp MP4.
    Do nằm sau [mdat] và [moov], không làm lệch offset bảng stco/co64 nên VLC phát bình thường 100%.
    """
    orig_bytes = src_mp4.read_bytes()
    payload = STEGO_MAGIC + secret_text.encode("utf-8")
    box_size = 8 + len(payload)
    free_box = struct.pack(">I4s", box_size, b"free") + payload
    dst_mp4.write_bytes(orig_bytes + free_box)
    return {
        "src_size": len(orig_bytes),
        "dst_size": len(orig_bytes) + box_size,
        "injected_offset": f"0x{len(orig_bytes):08X}",
        "free_box_size": box_size,
        "payload_len": len(payload),
    }


def scan_and_extract_free_boxes(mp4_path: Path) -> list[dict]:
    """Giải phẫu đệ quy cây Box MP4, phát hiện hộp [free]/[skip] bất thường và trích xuất dữ liệu ẩn."""
    findings = []
    file_size = mp4_path.stat().st_size

    def _walk(f, start: int, end: int, depth: int = 0):
        pos = start
        while pos + 8 <= end:
            f.seek(pos)
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            size, btype = struct.unpack(">I4s", hdr)
            hlen = 8
            if size == 1:
                size = struct.unpack(">Q", f.read(8))[0]
                hlen = 16
            elif size == 0:
                size = end - pos
            if size < hlen or pos + size > end:
                break
            bname = btype.decode("ascii", errors="replace")
            if btype in (b"free", b"skip"):
                f.seek(pos + hlen)
                body = f.read(size - hlen)
                non_zero_ratio = (sum(1 for b in body if b != 0) / len(body)) if body else 0.0
                ent = shannon_entropy(body)
                suspicious = (non_zero_ratio > 0.05) or (ent > 2.0) or (STEGO_MAGIC in body)
                extracted = None
                if STEGO_MAGIC in body:
                    idx = body.find(STEGO_MAGIC)
                    extracted = body[idx + len(STEGO_MAGIC):].decode("utf-8", errors="replace")
                findings.append({
                    "box": bname,
                    "offset": f"0x{pos:08X}",
                    "size_bytes": size,
                    "non_zero_pct": round(non_zero_ratio * 100, 2),
                    "entropy": round(ent, 3),
                    "suspicious": suspicious,
                    "extracted_message": extracted,
                })
            if btype in CONTAINER_BOXES and depth < 4:
                _walk(f, pos + hlen, pos + size, depth + 1)
            pos += size

    with open(mp4_path, "rb") as f:
        _walk(f, 0, file_size, 0)
    return findings


if __name__ == "__main__":
    samples = Path("samples")
    orig = samples / "vid_orig.mp4"
    stego = samples / "vid_stego_free.mp4"
    if not orig.exists():
        print("[!] Cần tệp samples/vid_orig.mp4 để chạy Thực nghiệm 3.")
    else:
        secret = "COPYRIGHT_KMA_AT210543 | OWNER=NguyenHongSon | CASE_ID=VF-2026-03"
        print("=== [1] NHÚNG THÔNG ĐIỆP VÀO HỘP [free] ===")
        print(embed_in_free_box(orig, stego, secret))
        for p in [orig, stego]:
            print(f"\n=== [2] GIẢI PHẪU QUÉT HỘP [free]/[skip] TRÊN: {p.name} ===")
            res = scan_and_extract_free_boxes(p)
            if not res:
                print("  (Không có hộp [free]/[skip] bất thường)")
            for item in res:
                print(" ", item)
