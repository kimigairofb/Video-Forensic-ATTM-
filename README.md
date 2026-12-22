# GÓI MÃ NGUỒN THỰC NGHIỆM: ĐIỀU TRA SỐ TRONG TỆP VIDEO (VIDEO FORENSICS)

Đề tài: **NGHIÊN CỨU CÁC KỸ THUẬT ĐIỀU TRA SỐ TRONG TỆP VIDEO (MP4/MOV – H.264/H.265)**  
Sinh viên thực hiện: Nguyễn Hồng Sơn – AT210543 – Lớp L04 – Nhóm 15

## 1. Chuẩn bị môi trường
1. Cài đặt Python 3.10+ và các thư viện cần thiết:
   ```bash
   pip install -r requirements.txt
   ```
2. Đảm bảo đã cài đặt và thêm vào biến môi trường PATH (hoặc đặt cùng thư mục dự án):
   - `ffmpeg.exe` và `ffprobe.exe`
   - `exiftool.exe`
   - `untrunc.exe` (tải bản Windows tại https://github.com/anthwlock/untrunc/releases)

## 2. Chuẩn bị 02 clip mẫu đời thật từ điện thoại
Quay 02 clip bằng điện thoại (1080p – 30fps, bật GPS, đặt cố định quay ngang, chép sang máy bằng cáp USB) và đặt vào thư mục `samples/`:
1. `samples/vid_orig.mp4`: Dài 25–30 giây (có đồng hồ bấm giây ở góc sau; giây 0–9 giữ ổn định/thao tác nhẹ, giây 10–12 đặt 1 vật màu nổi vào giữa bàn, giây 13–25 giữ ổn định).
2. `samples/vid_ref_healthy.mp4`: Quay liền ngay sau đó 6–8 giây với CÙNG điện thoại, CÙNG hướng ngang và CÙNG 1080p 30fps.

## 3. Lộ trình chạy 06 Thực nghiệm
- **Bước 0 (Tạo toàn bộ biến thể mẫu tự động):**
  ```bash
  python generate_video_samples.py
  ```
- **TN 1 – Niêm phong toàn vẹn & Magic Bytes:**
  ```bash
  python integrity_vault.py
  ```
- **TN 2 – Phân tích & đối chiếu Metadata đa luồng:**
  ```bash
  python video_metadata.py
  ```
- **TN 3 – Giấu tin hộp [free] MP4 & Giải phẫu phát hiện/trích xuất:**
  ```bash
  python video_box_stego.py
  ```
- **TN 4 – Phân tích Bitrate chuẩn hóa (0,03s) & Chuỗi GOP trên 4 mẫu đối chứng:**
  ```bash
  python extract.py
  python visualize.py
  ```
- **TN 5 – Phát hiện giả mạo nội khung (ELA/ORB trên I-frame) & Đối chiếu luồng Âm thanh:**
  ```bash
  python video_intra_audio_check.py
  ```
- **TN 6 – Chẩn đoán cây Box MP4 hỏng mất [moov] & Phục hồi bằng untrunc:**
  ```bash
  python video_box_inspector.py
  .\untrunc.exe samples\vid_ref_healthy.mp4 samples\vid_corrupt_nomoov.mp4
  python video_box_inspector.py
  ```
