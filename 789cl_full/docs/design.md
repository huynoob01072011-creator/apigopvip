# Thiết kế

CLI Node.js 22+ đọc các kênh dữ liệu của 789club. Đăng nhập qua website bằng Playwright/Chromium như bản gốc, bắt token từ phản hồi OAuth/lobby rồi lưu phiên vào file cục bộ 0600. Adapter WSS dùng JSON (dữ liệu server dạng `[5,{cmd,...}]` cho cả MiniGame và game native), chỉ gửi những bản tin đăng nhập/đăng ký dữ liệu/lịch sử/heartbeat đã xác định từ bundle. Các API HTTP cục bộ chỉ đọc trạng thái và lịch sử.

Cấu hình endpoint nằm trong `src/games.js`; miền web, trang login và API login nằm trong `src/c789-url.js` và `.env` (`C789_URL`, `C789_WEB_URL`, `C789_API_ORIGIN`). Sicbo 407 để `enabled:false` vì chưa có endpoint provider thật; adapter hiện đọc trạng thái Cocos trong trình duyệt khi chọn tay.

Snapshot, kết quả và lịch sử được lưu theo game; dữ liệu thô được che bí mật. API HTTP cục bộ phục vụ bản ghi đã thu, có trạng thái sức khỏe của từng adapter. Không đưa phiên, mật khẩu hoặc dữ liệu tài khoản thật vào Git.

Kiểm tra gồm giải mã, lọc bí mật, chuẩn hóa phiên/kết quả, bộ nhớ lịch sử, handshake của adapter và chọn đúng game theo từng file. Chưa có tài khoản 789club nên chưa có phiên chạy live; game chưa xác nhận phải được đánh dấu, không tạo kết quả mẫu để thay thế.
