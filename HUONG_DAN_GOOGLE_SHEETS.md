# Hướng dẫn nối Google Sheets để lưu tài khoản (miễn phí)

Mục đích: tài khoản đăng ký/đăng nhập được lưu trong một Google Sheet của bạn, không mất khi ứng dụng trên Streamlit Cloud khởi động lại.

**Bước 1. Tạo Google Sheet.** Vào sheets.google.com, tạo một bảng tính mới (ví dụ *CreatorFlow Accounts*). Sao chép **Sheet ID** nằm giữa `/d/` và `/edit` trong địa chỉ trang. Không cần tạo tab, ứng dụng tự tạo ba tab `users`, `logs`, `settings`.

**Bước 2. Tạo Service Account (miễn phí).** Vào console.cloud.google.com, tạo một dự án mới. Mở *APIs & Services → Library*, bật **Google Sheets API** (nên bật thêm **Google Drive API**). Mở *IAM & Admin → Service Accounts → Create service account*, đặt tên bất kỳ. Vào tài khoản vừa tạo, chọn *Keys → Add key → Create new key → JSON*, tệp JSON sẽ được tải về.

**Bước 3. Chia sẻ Sheet cho Service Account.** Mở tệp JSON, sao chép giá trị `client_email` (dạng `ten@du-an.iam.gserviceaccount.com`). Trong Google Sheet bấm *Share*, dán email đó và cấp quyền **Editor**. Không chia sẻ công khai cho ai khác.

**Bước 4. Dán cấu hình vào Streamlit Secrets.** Trên share.streamlit.io, bấm dấu ba chấm cạnh ứng dụng, chọn *Settings → Secrets*, dán nội dung mẫu trong tệp `secrets.toml.example` (điền `sheet_id`, thông tin từ tệp JSON và email quản trị viên của bạn vào `admin_emails`). Bấm Save rồi Reboot app.

**Bước 5. Kiểm tra.** Đăng ký tài khoản bằng email có trong `admin_emails`, vào trang *Hệ thống* và bấm *Kiểm tra kết nối*. Thấy trạng thái xanh và tên Google Sheet là thành công.

Lưu ý: tệp JSON là chìa khóa truy cập, **không** đưa lên GitHub và không gửi cho người khác. Sheet chứa email và mật khẩu đã băm, chỉ nên chia sẻ cho Service Account và chính bạn.

## Cấu trúc Google Sheet (tự tạo)

| Tab | Nội dung |
|---|---|
| `users` | id, email, name, pwd_hash (mật khẩu đã băm scrypt), role (admin/user), status (active/disabled), created_at, last_login |
| `logs` | Nhật ký: thời gian, người thực hiện, hành động, đối tượng, chi tiết |
| `settings` | Thiết lập chung: đóng/mở đăng ký, thông báo hệ thống |

## Phân quyền

- **Quản trị viên**: đăng ký bằng email có trong `admin_emails` (Secrets) sẽ tự có quyền quản trị; hoặc được quản trị viên khác nâng quyền trong trang *Người dùng*. Giao diện quản trị gồm Tổng quan quản trị, Người dùng, Nhật ký, Hệ thống.
- **Người dùng**: giao diện như hiện tại; không thể vào trang quản trị (máy chủ kiểm tra lại quyền ở mỗi lần chạy).

## Giới hạn cần biết

- Google Sheets giới hạn khoảng 60 lượt đọc/phút cho mỗi tài khoản dịch vụ; ứng dụng đã đệm dữ liệu 20 giây để tiết kiệm hạn mức. Phù hợp cho vài trăm người dùng, không phù hợp cho hàng nghìn người đăng nhập cùng lúc.
- Chỉ **tài khoản** được lưu trong Google Sheet. **Dữ liệu thu nhập** của từng người vẫn nằm trong máy chủ và có thể mất khi ứng dụng khởi động lại (người dùng vẫn đăng nhập được nhưng sẽ thấy dữ liệu trống).
- Sheet chứa email và mật khẩu đã băm: chỉ chia sẻ cho Service Account và chính bạn. Nếu tệp JSON bị lộ, hãy xóa khóa cũ trong Google Cloud và tạo khóa mới.
- Nhập sai mật khẩu 5 lần sẽ khóa đăng nhập 5 phút; trạng thái khóa này lưu trong bộ nhớ nên được xóa khi ứng dụng khởi động lại.
