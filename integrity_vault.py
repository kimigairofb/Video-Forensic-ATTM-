"""
Thực nghiệm 1 (Module 0): Kiểm tra Magic Bytes MP4/MOV, Niêm phong SHA-256 khối 64 KB
và Chuỗi nhật ký giám sát chống sửa ngầm (Hash-Chained Audit Log).
"""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

VAULT_DIR = Path("00_Integrity_Vault")
VAULT_FILE = VAULT_DIR / "evidence_vault.jsonl"
AUDIT_CHAIN_FILE = VAULT_DIR / "audit_chain.jsonl"
VN_TZ = timezone(timedelta(hours=7))

EXT_EXPECTED = {
    ".mp4": "MP4/MOV", ".mov": "MP4/MOV", ".m4v": "MP4/MOV",
    ".mkv": "MKV", ".avi": "AVI",
}


def now_vn() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S+07:00")


def detect_magic_type(file_path: Path) -> tuple[str, str, bool]:
    """Đọc 16 byte đầu xác định chữ ký thực của container video và phát hiện đổi đuôi file."""
    with open(file_path, "rb") as f:
        header = f.read(16)
    hex_head = " ".join(f"{b:02X}" for b in header[:12])
    detected = "UNKNOWN"
    if len(header) >= 8 and header[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free"):
        detected = "MP4/MOV"
    elif header.startswith(b"\x1a\x45\xdf\xa3"):
        detected = "MKV"
    elif header.startswith(b"RIFF") and header[8:12] == b"AVI ":
        detected = "AVI"
    expected = EXT_EXPECTED.get(file_path.suffix.lower(), "OTHER")
    spoofed = (expected != "OTHER" and detected != expected) or (
        expected == "OTHER" and detected == "MP4/MOV"
    )
    return detected, hex_head, spoofed


def calculate_sha256(file_path: Path, chunk_size: int = 65536) -> str:
    """Tính mã băm SHA-256 theo từng khối 64 KB để tối ưu RAM cho tệp video dung lượng lớn."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for block in iter(lambda: f.read(chunk_size), b""):
            h.update(block)
    return h.hexdigest()


def get_last_chain_hash() -> str:
    if not AUDIT_CHAIN_FILE.exists():
        return "0" * 64
    lines = [ln.strip() for ln in AUDIT_CHAIN_FILE.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return "0" * 64
    return json.loads(lines[-1])["entry_hash"]


def append_audit_log(action: str, evidence_id: str, examiner: str, details: dict) -> dict:
    """Ghi nhật ký giám sát theo cơ chế chuỗi băm chống sửa đổi ngầm."""
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    prev_hash = get_last_chain_hash()
    record = {
        "timestamp": now_vn(),
        "action": action,
        "evidence_id": evidence_id,
        "examiner": examiner,
        "details": details,
        "prev_log_hash": prev_hash,
    }
    canonical = json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8")
    record["entry_hash"] = hashlib.sha256(canonical).hexdigest()
    with open(AUDIT_CHAIN_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def seal_evidence(file_path: Path, evidence_id: str, examiner: str = "Nguyen Hong Son") -> dict:
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    detected, hex_head, spoofed = detect_magic_type(file_path)
    sha = calculate_sha256(file_path)
    entry = {
        "evidence_id": evidence_id,
        "file_name": file_path.name,
        "file_size": file_path.stat().st_size,
        "magic_type": detected,
        "hex_head": hex_head,
        "extension_spoofed": spoofed,
        "sha256": sha,
        "sealed_at": now_vn(),
    }
    with open(VAULT_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    append_audit_log("SEAL", evidence_id, examiner, {"sha256": sha, "magic": detected, "spoofed": spoofed})
    return entry


def verify_evidence(file_path: Path, evidence_id: str, examiner: str = "Nguyen Hong Son") -> dict:
    if not VAULT_FILE.exists():
        raise FileNotFoundError("Chưa có kho niêm phong evidence_vault.jsonl!")
    target = None
    for ln in VAULT_FILE.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            obj = json.loads(ln)
            if obj["evidence_id"] == evidence_id:
                target = obj
    if not target:
        raise KeyError(f"Không tìm thấy mã chứng cứ {evidence_id}")
    detected, hex_head, spoofed = detect_magic_type(file_path)
    cur_sha = calculate_sha256(file_path)
    matched = (cur_sha == target["sha256"])
    verdict = "NGUYÊN VẸN (KHỚP SHA-256)" if matched else "BỊ BIẾN ĐỔI (SAI KHÁC SHA-256)"
    append_audit_log("VERIFY", evidence_id, examiner, {
        "file": file_path.name, "sha256": cur_sha, "verdict": verdict, "spoofed": spoofed
    })
    return {"verdict": verdict, "matched": matched, "magic": detected, "hex_head": hex_head, "spoofed": spoofed, "sha256": cur_sha}


def verify_audit_chain() -> tuple[bool, int]:
    if not AUDIT_CHAIN_FILE.exists():
        return True, 0
    lines = [ln.strip() for ln in AUDIT_CHAIN_FILE.read_text(encoding="utf-8").splitlines() if ln.strip()]
    expected_prev = "0" * 64
    for i, ln in enumerate(lines):
        rec = json.loads(ln)
        if rec.get("prev_log_hash") != expected_prev:
            return False, i
        saved_hash = rec.pop("entry_hash", "")
        canonical = json.dumps(rec, sort_keys=True, ensure_ascii=False).encode("utf-8")
        if hashlib.sha256(canonical).hexdigest() != saved_hash:
            return False, i
        expected_prev = saved_hash
    return True, len(lines)


if __name__ == "__main__":
    samples = Path("samples")
    orig = samples / "vid_orig.mp4"
    spoof_ext = samples / "vid_spoofed_ext.bin"
    cut_vid = samples / "vid_cut_7s.mp4"
    if not orig.exists():
        print("[!] Vui lòng đặt tệp samples/vid_orig.mp4 trước khi chạy.")
    else:
        print("=== [1] NIÊM PHONG CHỨNG CỨ GỐC ===")
        info = seal_evidence(orig, "EV_VID_01")
        print(json.dumps(info, indent=2, ensure_ascii=False))
        for p in [orig, spoof_ext, cut_vid]:
            if p.exists():
                print(f"\n=== [2] KIỂM CHỨNG: {p.name} ===")
                print(json.dumps(verify_evidence(p, "EV_VID_01"), indent=2, ensure_ascii=False))
        ok, cnt = verify_audit_chain()
        print(f"\n=== [3] KIỂM TRA CHUỖI NHẬT KÝ ({cnt} bản ghi) ===")
        print("[OK] Toàn vẹn chuỗi lưu giữ chứng cứ (Chain of Custody)" if ok else "[!] PHÁT HIỆN SỬA NGẦM NHẬT KÝ!")
