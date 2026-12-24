# Giao thức và dữ liệu đã quan sát

Thông tin lấy từ lưu lượng website và cấu hình frontend ngày 13/10/2026. Các endpoint/ID có thể thay đổi theo nhà cung cấp; dữ liệu được giữ nguyên kiểu số/chuỗi từ wire.

## Đăng nhập

Website `https://web.sunwin.republican/?affId=Sunwin` thực hiện đăng nhập; phản hồi hợp lệ có `accessToken`, `info`, `signature`, thường có `refreshToken`, `expireIn` và `wsToken`. `expireIn` quan sát là thời điểm hết hạn tính theo Unix milliseconds. API Sunwin dùng `Authorization: <accessToken>` nguyên dạng. Provider sport dùng token riêng từ `https://sport.azhkthg1.com/?command=get-token`.

Không suy đoán login API từ mật khẩu: Chromium dùng chính luồng đăng nhập của website. Có thể dùng `sessions/session.json` đã đăng nhập cho các game native/provider, nhưng Sicbo vẫn cần mở website bằng thông tin `.env`.

## WSS native

| Hành động | Frame |
|---|---|
| Đăng nhập | `[1, zone, username, password, {info, signature, ...}]` |
| Xác nhận đăng nhập | `[1, true, ...]` |
| Đăng ký dữ liệu | `[6, zone, plugin, {cmd, ...}]` |
| Dữ liệu game | `[5, {cmd, ...}]` |
| Ping | `[7, pingZone, sequence, 0]` |
| Vào phòng Bầu Cua | `[3, "Simms", rid, pwd]` từ phản hồi `cmd:307` |

Tài Xỉu mã hóa MessagePack; các game native còn lại dùng JSON. Một số WSS cần query `token=<wsToken>`, một số chỉ cần thông tin đăng nhập trong frame. Các giá trị này nằm trong `src/games.js`.

Tài Xỉu đăng ký `1005`, nhận `sid` và `htr`; kết quả `1003/1004`, trường xúc xắc `d1/d2/d3`. Frame kết quả có thể thiếu `sid`, nên adapter giữ mã phiên từ frame trạng thái trước đó. Các dòng cầu cũ có thể dùng `resultRaw` thay vì ba mặt xúc xắc tách riêng.

Nhóm Sun Rồng/Lân/Phụng/Rồng Hổ và livestream đăng ký `1950`. Snapshot dùng `1950/202`, kết quả đã quan sát thuộc `907/1956` và riêng Sun Rồng thêm `1962`. Payload của từng game khác nhau: trường `sid`, `sessionId`, `htr`, `gr`, `h`, `rs` hoặc các trường kết quả riêng được giữ nguyên; không ép mọi game thành ba xúc xắc. Sun Phụng `907` chỉ thông báo kết thúc: collector bổ sung `lastFlightRate` từ `914.aM` cuối cùng cùng mã phiên; nếu không quan sát được thì để null. Đây là hệ số bay cuối quan sát, chưa cộng jackpot; cầu `gr` giữ giá trị server công bố. Bầu Cua dùng tìm phòng `307`, trạng thái `202`, cập nhật cược `1103` và kết quả xúc xắc `1104.rt`. Mã phiên Bầu Cua lấy từ trường `d` dạng `BC...` khi server cung cấp.

## C5 livestream (streamingtp)

Chín bàn LIVE Creator-5 (Sunwin và 789club dùng chung các bàn streamingtp này): Rồng Hổ Live 320, Xóc Đĩa Live (C5) 321, Sicbo Live (C5) 322, Bầu Cua Live (C5) 323, Baccarat Live (C5) 324, Tài Xỉu Jackpot (C5) 327, Baccarat Long Bảo 328, Xóc Đĩa Jackpot (C5) 329, Roulette (C5) 435. Adapter `src/c5live-client.js` nối thẳng `wss://<game>-api.streamingtp.com/ws?gameId=<agent>&tableId=<table>` (không gửi login/token; server trả dữ liệu observer). Frame JSON: `code 100` snapshot kèm `history[]`, `code 101` cập nhật trạng thái ván, `code 104` kết quả; một số bàn gửi thêm yêu cầu lịch sử `code 211/216` khi mở socket (không có reply code riêng). Các frame `106/109/114` (bets history/top winners/top tips) bị bỏ qua. Đã kiểm chứng live bằng Chromium (mở từng tile) và bằng Node trực tiếp.

## Provider HTTPS/WSS

Volta cần gọi `/user/getUserByToken?token=...` để khởi tạo phiên provider. API `/volta` dùng `agentId=1`, token ở cả query và header `token`; `/volta/history` cũng yêu cầu header này. Thiếu header có thể trả HTTP 500; thiếu khởi tạo có thể trả chuỗi rỗng dù HTTP 200. Phản hồi lịch sử có thể là JSON bên trong chuỗi JSON, cần giải mã thêm một lớp. Trường `0` là tổng số và `1` là mảng kết quả; mỗi hàng có `10` mã phiên, `11` bên thắng, `13` proof/MD5. WSS `novoga` cung cấp cập nhật nhanh: event `current`, league `2` chứa hàng event với `8` mã phiên, `25` bên thắng (`0` chưa có, `1` Home, `2` Away), `29` MD5 và `30` khóa mở đã công bố.

VoltaS `/events`, `/statistics`, `/agents/123/settings` dùng header `token`. Hàng event có `8` mã phiên, `34` trạng thái; thống kê `winTeams` chỉ là chuỗi kết quả, không có mã phiên. Endpoint WSS được lấy từ setting thay vì dựng token giả.

Đá Gà `/session` dùng header `token` và `lng: vi`. Trường `3` mã phiên, `7` trạng thái (`open`, `closed`, `settled`), `11` bên thắng (`Meron`, `Wala`, `Draw`). `closed` chưa đồng nghĩa đã có kết quả. `/session/statistic` có trường `0` là chuỗi các hàng với `0` bên thắng, `1` vị trí thống kê. WSS gửi JSON mã hóa hai lần: parse lần đầu ra chuỗi, parse lần hai ra array; channel `1` là session và `3` là statistic, payload ở index `3`. Không lấy số thứ tự thống kê làm mã phiên.

Sun Thể Thao đọc danh sách bóng đá (`sportId=1`) và gửi `SUB:s:1` trên WSS. Các sự kiện `event_up`, `event_ins`, `event_rm` được giữ; sự kiện có trạng thái kết thúc được lưu là kết quả quan sát. Chưa triển khai tải lại toàn bộ lịch sử kết quả thể thao.

## Sicbo MD5

Website đổi token qua `/v2/auth/token/login` rồi mở Socket.IO với `EIO=3`. Binary cần codec riêng của frontend. Collector hiện dùng mô hình đã giải mã của `GameDirector3979` trong Chromium:

- `sessionId`: số phiên, dạng chuỗi có thể bắt đầu bằng `#`.
- `md5`: cam kết công khai của phiên.
- `keyResult`: khóa mở và chuỗi kết quả sau khi công bố.
- `lastGameResults.diceResult`: `dices`, `score`, `type`.
- `resultHistory`: chuỗi mã kết quả, thiếu mã phiên từng mục.
- `state`: mã trạng thái có thể là số hoặc chuỗi; `3/4` có kết quả, `1/2` là chờ/đặt cược.

Các trường này là dữ liệu game công bố. Credential đăng nhập, token và chữ ký phiên được che trước khi ghi dữ liệu.
