# 789club API Data (789cl)

Node.js thu dữ liệu thực tế của 22 game 789club: WSS JSON, API HTTPS, snapshot, lịch sử và kết quả. Có API HTTP cục bộ và file JSON/JSONL riêng cho từng game. Danh sách endpoint nằm trong [docs/endpoints.json](docs/endpoints.json), URL cấu hình nằm trong [docs/observed-urls.json](docs/observed-urls.json).

## Chạy

Cần Node.js 22.9+ và Chromium. Cài lần đầu:

```bash
npm ci
npx playwright install --with-deps chromium
cp .env.example .env
```

Điền `C789_USERNAME` và `C789_PASSWORD` trong `.env` trên máy của bạn, sau đó:

```bash
npm start
```

Chương trình đăng nhập qua website `https://play.789club.hamburg/?affId=789` để lấy access token, WS token, refresh token và chữ ký phiên. Trang login có thể đổi bằng `C789_WEB_URL`; miền web dùng cho `Origin` đặt bằng `C789_URL`. Form đăng nhập được điền tự động ở viewport 1365×768 theo toạ độ lobby của 789club; nếu 789club đổi giao diện, cập nhật toạ độ trong `src/browser-login.js`. Phiên lưu cục bộ ở `sessions/session.json`; tự làm mới khi hết hạn. Mật khẩu và phiên được loại khỏi Git. Nếu đã có Chromium hệ thống, đặt `C789_CHROMIUM_PATH=/usr/bin/chromium` trong `.env`.

## Chạy file riêng cho từng game

Sau khi cài dependency và điền `.env`, chọn file tương ứng trong bảng bên dưới. Ví dụ Sun Phụng:

```bash
node sunphungapi.js
```

File tự đọc `.env` trong thư mục dự án, chỉ thu game đã chọn và in mỗi bản tin dữ liệu thành một dòng JSON ra terminal. Dữ liệu có `game`, `sessionId`, `kind`, `source`, `at` và `payload`; snapshot có lịch sử server trả, sự kiện `result` có kết quả công bố. Thông báo kết nối/khởi động nằm ở stderr. Vẫn lưu dữ liệu vào `data/` như trước. Các file dùng chung module trong `src/`, nên giữ nguyên cấu trúc repo khi chạy.

```bash
node sunphungapi.js --duration 60
node sunphungapi.js --server --port 3001
node xocdiatulinhapi.js --tu-linh-room con-muc
```

Mặc định file riêng chạy liên tục và không mở server HTTP. `--server` hoặc `--port` bật API cục bộ khi cần. `Ctrl+C` để dừng. Có thể dùng `--help` để xem lựa chọn. Cấu hình `C789_GAMES=all` không làm file riêng chuyển sang đọc các game khác.

## Chạy collector tổng hợp

Mặc định chạy liên tục, đọc cả 22 game và mở API tại `http://127.0.0.1:3000`. Khởi động có thể mất vài phút vì phải tải website; `Ctrl+C` dừng và lưu dữ liệu. Các lựa chọn:

```bash
npm run games
npm run login
npm start -- --games tai-xiu,sun-rong,volta --duration 120
npm start -- --games all --port 3001
npm start -- --games xoc-dia-tu-linh --tu-linh-room con-muc
npm start -- --games tai-xiu --no-server
```

`--duration` tính từ khi các adapter khởi động xong; `0` chạy liên tục. Phòng của game 14 trên 789club là Con Mực (Squid): `--tu-linh-room con-muc` (mặc định). Bốn phòng Hoàng Kim Long/Chu Tước/Huyền Vũ/Bạch Hổ của Sunwin không tồn tại trên server 789club (plugin `SD_*` bị bỏ qua không có frame). Sicbo 407 chạy bằng Node provider client (xeuigogo, service 3986) như 789test; reader trình duyệt cũ được giữ làm dự phòng nhưng không nối mặc định.

## Các game

| File riêng | Key | Game | Cách đọc |
|---|---|---|---|
| `taixiuapi.js` | `tai-xiu` | Tài Xỉu | MiniGame JSON, `taixiuCommonPlugin`, cmd 21xx |
| `taixiuliveapi.js` | `tai-xiu-live` | Tài Xỉu Live | WSS JSON |
| `sunphungapi.js` | `sun-phung` | Sun Phụng / IronMan | WSS JSON `ws-game/ironman` |
| `sunrongapi.js` | `sun-rong` | Sun Rồng | WSS JSON `ws-game/dragonwheel` |
| `sunronghoapi.js` | `sun-rong-ho` | Sun Rồng Hổ | WSS JSON `ws-game/dragontiger` + token query |
| `xocdialiveapi.js` | `xoc-dia-live` | Xóc Đĩa Live | WSS JSON |
| `xocdiatulinhapi.js` | `xoc-dia-tu-linh` | Xóc Đĩa Tứ Linh | WSS JSON `ws-xdcm`, 4 phòng |
| `baucualocthuapi.js` | `bau-cua-loc-thu` | Bầu Cua Lộc Thú | WSS JSON `ws-xdcm` |
| `baucuaapi.js` | `bau-cua` | Bầu Cua | WSS JSON `ws-card`, vào phòng để đọc |
| `sunthethaoapi.js` | `sun-the-thao` | Sun Thể Thao | HTTPS + WSS |
| `voltaapi.js` | `volta` | Volta | HTTPS + WSS |
| `dagaapi.js` | `da-ga` | Đá Gà | HTTPS + WSS JSON lồng |
| `sicbomd5api.js` | `sicbo-md5` | Sicbo MD5 / Tài Phú | Provider Socket.IO xeuigogo (Node); bật mặc định |

Tứ Linh và Lộc Thú dùng chung một socket, tách dữ liệu theo `gid`. Tránh mở thêm website/chương trình bằng cùng tài khoản khi thu dữ liệu vì server có thể đóng phiên cũ.

789club không có `508` (Sun Lân) và `325` (VoltaS), nên hai game này đã bị loại khỏi project.

## API đọc dữ liệu

```bash
curl http://127.0.0.1:3000/health
curl http://127.0.0.1:3000/games
curl http://127.0.0.1:3000/games/tai-xiu
curl http://127.0.0.1:3000/games/tai-xiu/latest
curl http://127.0.0.1:3000/games/tai-xiu/snapshot
curl 'http://127.0.0.1:3000/games/tai-xiu/history?limit=100'
curl 'http://127.0.0.1:3000/games/tai-xiu/results?limit=100'
```

Thay `tai-xiu` bằng bất kỳ key trong bảng. Chỉ chấp nhận GET. `limit` từ 1 đến 2000; kết quả theo thứ tự cũ đến mới, lấy các bản ghi gần nhất. `/games/:key` chứa `currentSessionId`, `snapshot`, `latest`, `history`, `results`, số bản tin và trạng thái kết nối. `/health` có lỗi lưu trữ và trạng thái từng game.

Dữ liệu ghi trong `data/<key>.json` và `data/<key>.jsonl`. JSONL giữ các sự kiện và nguồn dữ liệu. JSON giữ snapshot và tối đa 2000 mục lịch sử/kết quả, phục hồi các mục này khi chạy lại. `source: server` là lịch sử server cung cấp; `source: observed` là kết quả thu được khi chương trình chạy. Payload gốc được giữ để có thể đọc các trường riêng của từng game.

## Phạm vi dữ liệu

Lịch sử là phần server trả cho tài khoản và các kết quả tích lũy trong thời gian chạy. Đây không phải toàn bộ kho lịch sử của nhà cung cấp. Volta lấy 20 kết quả gần nhất mỗi 30 giây; các API trạng thái được gọi mỗi 10 giây. Sun Thể Thao lấy bóng đá live/lịch thi đấu 2 ngày và các sự kiện kết thúc quan sát được. Một số game chỉ trả chuỗi kết quả/thống kê, thiếu mã phiên; chương trình giữ `sessionId: null` cho các mục này, không suy ra mã phiên.

Đá Gà chỉ ghi kết quả phiên khi trạng thái `settled` và có trường thắng; thống kê cầu được lưu ở `/history`. Lưu ý API HTTP của Đá Gà (`cofibeui.sportb2.com`) bị Cloudflare chặn automation (403 bot challenge) nên lần chạy live hiện tại báo `error` ở `data/da-ga.json` thay vì dữ liệu — cấu hình domain/agent/token vẫn đúng theo bundle SBDaga. Sun Phụng giữ `lastFlightRate` quan sát ở bản tin bay cuối của phiên; giá trị này chưa cộng jackpot, lịch sử `gr` giữ hệ số server cung cấp. Sicbo giữ MD5 công khai, khóa mở kết quả sau phiên và mặt xúc xắc từ provider Socket.IO (xeuigogo) qua Node client, giống 789test.

Danh sách game lấy từ lobby sau khi đăng nhập thật (61 game trong config, 58 đang bật) nằm ở [docs/game-list-789club.json](docs/game-list-789club.json). Lần chạy live `--games all` 35 giây: các game WS trừ Tứ Linh đều `streaming` có dữ liệu thật; Xóc Đĩa Con Mực (14) đã `streaming` với plugin `SD_ConMucPlugin`, Sun Thể Thao và Volta có dữ liệu qua provider HTTP polling.

Chương trình chỉ gửi đăng nhập, đăng ký luồng, vào phòng quan sát và heartbeat; các yêu cầu lấy dữ liệu là GET. Token không phải URL cố định: nó gắn với phiên, tài khoản và hạn dùng. URL video/asset có thể đổi khi website phát hành bản mới. Không có token hoặc mật khẩu thật trong repo; cần cấu hình `.env` trên máy chạy.

## C5 livestream (streamingtp)

Chín bàn LIVE Creator-5 (789club và 789club dùng chung các bàn streamingtp này): Rồng Hổ Live 320, Xóc Đĩa Live (C5) 321, Sicbo Live (C5) 322, Bầu Cua Live (C5) 323, Baccarat Live (C5) 324, Tài Xỉu Jackpot (C5) 327, Baccarat Long Bảo 328, Xóc Đĩa Jackpot (C5) 329, Roulette (C5) 435. Adapter `src/c5live-client.js` nối thẳng `wss://<game>-api.streamingtp.com/ws?gameId=<agent>&tableId=<table>` (không gửi login/token; server trả dữ liệu observer). Frame JSON: `code 100` snapshot kèm `history[]`, `code 101` cập nhật trạng thái ván, `code 104` kết quả; một số bàn gửi thêm yêu cầu lịch sử `code 211/216` khi mở socket (không có reply code riêng). Các frame `106/109/114` (bets history/top winners/top tips) bị bỏ qua. Đã kiểm chứng live bằng Chromium (mở từng tile) và bằng Node trực tiếp.

Lưu ý Đá Gà 326: API `cofibeui.sportb2.com` chặn automation bằng Cloudflare (403); mở bằng Chromium headed thì qua được Cloudflare nhưng provider trả `418 Service currently in maintenance` (kiểm chứng 2026-12-14) nên game tạm thời không lấy được dữ liệu — trạng thái lỗi hiển thị trong `data/da-ga.json`.

## Kiểm chứng

```bash
npm test
npm run check
```

[docs/validation.json](docs/validation.json) ghi trạng thái kiểm chứng: unit test đã chạy và đã có live run với tài khoản 789club thật (đăng nhập bằng trình duyệt). [docs/game-list-789club.json](docs/game-list-789club.json) là danh sách game trong lobby sau đăng nhập. [docs/protocol.md](docs/protocol.md) mô tả handshake, mã bản tin và các trường đã xác định từ bundle.
