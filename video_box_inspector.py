"""
Thực nghiệm 6: Giải phẫu đệ quy cấu trúc cây Box/Atom chuẩn ISO BMFF
để chẩn đoán lỗi mất hộp mục lục [moov] và kiểm chứng sau khi phục hồi bằng untrunc.
"""
import struct
import subprocess
from pathlib import Path

CONTAINER_BOXES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"udta"}


def parse_boxes(file_obj, start: int, end: int, depth: int = 0, findings: dict | None = None) -> list[str]:
    lines, pos = [], start
    while pos + 8 <= end:
        file_obj.seek(pos)
        header = file_obj.read(8)
        if len(header) < 8:
            break
        size, box_type = struct.unpack(">I4s", header)
        header_len = 8
        if size == 1:
            size = struct.unpack(">Q", file_obj.read(8))[0]
            header_len = 16
        elif size == 0:
            size = end - pos
        if size < header_len or pos + size > end:
            lines.append(f"{'  ' * depth}[!] Box cắt cụt tại offset 0x{pos:08X}")
            break
        bname = box_type.decode("ascii", errors="replace")
        indent = "  " * depth + ("|-- " if depth > 0 else "")
        lines.append(f"{indent}[{bname}] offset=0x{pos:08X} | size={size:>11,} bytes")
        if findings is not None and depth == 0:
            findings["top_boxes"].append(bname)
            if box_type == b"moov":
                findings["has_moov"] = True
            if box_type == b"mdat":
                findings["has_mdat"] = True
                findings["mdat_size"] += size
        if box_type in CONTAINER_BOXES and depth < 4:
            lines.extend(parse_boxes(file_obj, pos + header_len, pos + size, depth + 1, findings))
        pos += size
    return lines


def inspect_mp4(mp4_path: Path) -> None:
    print(f"\n================ GIẢI PHẪU CÂY BOX: {mp4_path.name} ================")
    findings = {"top_boxes": [], "has_moov": False, "has_mdat": False, "mdat_size": 0}
    with open(mp4_path, "rb") as f:
        tree = parse_boxes(f, 0, mp4_path.stat().st_size, 0, findings)
    for ln in tree[:45]:
        print(" ", ln)
    if len(tree) > 45:
        print(f"  ... ({len(tree) - 45} box con khác)")
    res = subprocess.run(["ffprobe", "-v", "error", "-show_format", str(mp4_path)],
                         capture_output=True, text=True, check=False)
    status = "PHÁT ĐƯỢC BÌNH THƯỜNG" if res.returncode == 0 else f"LỖI PHÁT: {res.stderr.strip().splitlines()[-1]}"
    print(f"  >> Top-level Boxes : {' -> '.join(findings['top_boxes'])}")
    print(f"  >> Trạng thái [moov]: {'CÓ' if findings['has_moov'] else 'THIẾU HOÀN TOÀN (CẦN UNTRUNC)'}")
    print(f"  >> Dung lượng [mdat]: {findings['mdat_size'] / (1024*1024):.2f} MB")
    print(f"  >> Kiểm tra ffprobe : {status}")


if __name__ == "__main__":
    samples = Path("samples")
    for name in ["vid_orig.mp4", "vid_corrupt_nomoov.mp4", "vid_corrupt_nomoov.mp4_fixed.mp4"]:
        p = samples / name
        if p.exists():
            inspect_mp4(p)
