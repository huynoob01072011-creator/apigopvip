# Thiết kế

CLI Node.js 22+ đọc các kênh dữ liệu thực tế quan sát trong website Sunwin. Đăng nhập qua Chromium để website thực hiện OAuth; lưu phiên vào file cục bộ 0600. Adapter WSS sử dụng JSON hoặc MessagePack, chỉ gửi những bản tin đăng nhập/đăng ký dữ liệu/lịch sử/heartbeat đã quan sát. Các API HTTP chỉ đọc trạng thái và lịch sử.

Mỗi game có bản ghi cấu hình và mức kiểm chứng. Snapshot, kết quả và lịch sử được lưu theo game; dữ liệu thô được che bí mật. API HTTP cục bộ phục vụ bản ghi đã thu, có trạng thái sức khỏe của từng adapter. Không đưa phiên, mật khẩu hoặc dữ liệu tài khoản thật vào Git.

Kiểm tra gồm giải mã, lọc bí mật, chuẩn hóa phiên/kết quả, bộ nhớ lịch sử và handshake của adapter, cùng các phiên chạy thực tế. Game không trả dữ liệu phải được đánh dấu lỗi/chưa xác nhận, không tạo kết quả mẫu để thay thế.
