# B52 API Data (b52)

Node.js thu dữ liệu thực tế của 20 game trên sảnh **B52** (`https://play.b52.promo`): MiniGame WSS, bàn LIVE Creator-5 (streamingtp), bàn Ktek (eno socket.io), Thể Thao và Volta. Bản này đăng nhập bằng **Chromium** (điền form canvas thật của B52), sau đó dùng client Node để thu dữ liệu; vẫn có `--http` để dùng thẳng `login.aspx` khi chạy headless. Có API HTTP cục bộ và file JSON/JSONL riêng cho từng game. Danh sách endpoint nằm trong [docs/endpoints.json](docs/endpoints.json), giao thức trong [docs/protocol.md](docs/protocol.md).

## Chạy

Cài lần đầu:

```bash
npm install
cp .env.example .env
```

Điền `B52_USERNAME` và `B52_PASSWORD` trong `.env` trên máy của bạn, sau đó:

```bash
npm run login
npm start -- --games all
```

`npm run login` mở Chromium (mặc định headless), bấm ĐĂNG NHẬP, điền tài khoản/mật khẩu vào form canvas rồi bắt response `login.aspx` thật để lấy token. Token được lưu trong `sessions/b52-session.json` và dùng làm `accessToken` cho mọi socket. Khi form đổi vị trí, chỉnh `B52_LOGIN_BUTTON`, `B52_USER_BOX`, `B52_PASS_BOX`, `B52_SUBMIT_BOX` trong `.env`; muốn xem cửa sổ trình duyệt đặt `B52_HEADED=1` hoặc chạy `node src/cli.js login --headed`. Nếu Chromium không chạy được, dùng `npm run login -- --http` (đăng nhập HTTP thuần, cùng token).

> Chạy `npm run login -- --http` khi triển khai trên server không có màn hình; nhánh HTTP đã được kiểm chứng và không cần Playwright.

Khi B52 đổi miền web, chỉ sửa `B52_URL`; khi đổi API/eno gateway, sửa `B52_API_ORIGIN`, `B52_SICBO_API`, `B52_SICBO_WS` — `Origin` gửi tới WSS/provider lấy từ `B52_URL`.

Phiên tự làm mới khi gần hết hạn (50 phút). Mật khẩu và phiên bị loại khỏi Git qua `.gitignore`.

## Chạy file riêng cho từng game

```bash
node taixiuapi.js
node baucuaminiapi.js --duration 60
node c5baucualiveapi.js --server --port 3003
```

File tự đọc `.env` trong thư mục dự án, chỉ thu game đã chọn và in mỗi bản tin dữ liệu thành một dòng JSON ra terminal. Dữ liệu có `game`, `sessionId`, `kind`, `source`, `at`, `result` và `payload`; `result` là bản tóm tắt đã chuẩn hoá (xúc xắc, tổng, tài/xỉu, chẵn/lẻ, mặt bầu cua, hệ số Aviator…). Thông báo kết nối nằm ở stderr. Vẫn lưu dữ liệu vào `data/`.

Mặc định file riêng chạy liên tục và không mở server HTTP. `--server` hoặc `--port` bật API cục bộ. `Ctrl+C` để dừng. `B52_GAMES=all` không làm file riêng chuyển sang đọc game khác.

## Chạy collector tổng hợp

Mặc định chạy liên tục, đọc cả 20 game và mở API tại `http://127.0.0.1:3003`.

```bash
npm run games
npm run login
npm start -- --games all
npm start -- --games tai-xiu,aviator --duration 120
npm start -- --games c5-bau-cua-live --port 3003
npm start -- --games tai-xiu --no-server
```

`--duration` tính từ khi các adapter khởi động xong; `0` chạy liên tục.

## Các game

| File riêng | Key | Game | Cách đọc |
|---|---|---|---|
| `taixiuapi.js` | `tai-xiu` | Tài Xỉu | MiniGame `taixiuPlugin` (subscribe 1005), kết quả 1003/1004 |
| `taixiumd5api.js` | `tai-xiu-md5` | Tài Xỉu MD5 | `taixiuKCBPlugin` (2000), kết quả 2006 kèm `md5`/`rs` |
| `xocdiaminiapi.js` | `xoc-dia-mini` | Xóc Đĩa Mini | `shakeDiskPlugin` (3000), kết quả 3006 (`d1` = số mặt đỏ 0..4) |
| `kenominiapi.js` | `keno-mini` | Keno Mini | `kenoPlugin` (8000), kết quả 8006 (`dices` = 20 số 1..80) |
| `baucuaminiapi.js` | `bau-cua-mini` | Bầu Cua Mini | `gourdCrabMiniPlugin` (9000), kết quả 9006 (`d1..d3` = eid 0..5) |
| `taixiu7api.js` | `tai-xiu-7` | Tài Xỉu 7 | `taixiuSevenPlugin` (11000), kết quả 11006 (`d1+d2` so với 7) |
| `taixiu777api.js` | `tai-xiu-777` | Tài Xỉu 777 | `taixiuSevenMiniPlugin` (12000), kết quả 12006 kèm `mSS` mini-slot |
| `taixiubaccaratapi.js` | `tai-xiu-baccarat` | Tài Xỉu Baccarat | `taixiuBaccaratPlugin` (13000), kết quả 13006 (`dices.pd*/bd*`) |
| `aviatorapi.js` | `aviator` | Aviator | `aviatorPlugin` (100000), kết quả 100007 (`odd` = hệ số nổ) |
| `c5rongholiveapi.js` | `c5-rong-ho-live` | Rồng Hổ Live (C5) | streamingtp `dragon-api`, bàn 314 |
| `c5xocdialiveapi.js` | `c5-xoc-dia-live` | Xóc Đĩa Live (C5) | `xocdia-api`, bàn 77786 |
| `c5xocdiajackpotapi.js` | `c5-xoc-dia-jackpot` | Xóc Đĩa Jackpot (C5) | `xocdia-api`, bàn 77785 |
| `c5sicboliveapi.js` | `c5-sicbo-live` | Sicbo Live (C5) | `sicbo-api`, bàn 77783 |
| `c5taixiujackpotapi.js` | `c5-tai-xiu-jackpot` | Tài Xỉu Jackpot (C5) | `api.streamingtp.com`, bàn 77782 |
| `c5baucualiveapi.js` | `c5-bau-cua-live` | Bầu Cua Live (C5) | `baucua-api`, bàn 77784 |
| `c5baccaratliveapi.js` | `c5-baccarat-live` | Baccarat Live (C5) | `baccarat-api`, bàn 77778 |
| `c5baccaratlongbaoapi.js` | `c5-baccarat-long-bao` | Baccarat Long Bảo (C5) | `api.streamingtp.com`, bàn 77779 |
| `sicbophuonghoangapi.js` | `sicbo-phuong-hoang` | Sicbo Phượng Hoàng | eno socket.io `serviceId 3996` |
| `thethaoapi.js` | `the-thao` | Thể Thao (K+) | HTTPS `gali.sb21.net`, feed `anten/novoga.sb21.net` |
| `voltaapi.js` | `volta-md5` | Volta MD5 | HTTPS `gali.sb21.net/volta` + lịch sử |

Chín game MiniGame dùng chung một socket `wss://minybordergs.weskb5gams.net/websocket` (zone `MiniGame`), tách dữ liệu theo `cmdRanges` vì payload không có `gid`. Sicbo Phượng Hoàng dùng gateway eno `wss://ws06.wsmt8g.cc/socket.io/`; gateway chỉ nhận một socket/provider token cho mỗi tài khoản tại một thời điểm nên CLI mở các bàn Ktek tuần tự (hiện chỉ còn Sicbo).

## API đọc dữ liệu

```bash
curl http://127.0.0.1:3003/health
curl http://127.0.0.1:3003/games
curl http://127.0.0.1:3003/games/tai-xiu
curl http://127.0.0.1:3003/games/tai-xiu/latest
curl http://127.0.0.1:3003/games/tai-xiu/snapshot
curl 'http://127.0.0.1:3003/games/tai-xiu/history?limit=100'
curl 'http://127.0.0.1:3003/games/tai-xiu/results?limit=100'
```

Thay `tai-xiu` bằng bất kỳ key trong bảng. Chỉ chấp nhận GET. `limit` từ 1 đến 2000; kết quả theo thứ tự cũ đến mới. `/games/:key` chứa `currentSessionId`, `snapshot`, `latest`, `history`, `results`, số bản tin và trạng thái kết nối. Mỗi mục `results` có thêm `result` tóm tắt và `payload` gốc.

Dữ liệu ghi trong `data/<key>.json` và `data/<key>.jsonl`. JSONL giữ các sự kiện và nguồn dữ liệu. JSON giữ snapshot và tối đa 2000 mục lịch sử/kết quả, phục hồi khi chạy lại. `source: server` là lịch sử server cung cấp; `source: observed` là kết quả thu khi chương trình chạy.

## Ý nghĩa `result` theo game

| Game | Trường |
|---|---|
| Tài Xỉu, Tài Xỉu MD5 | `dice[3]`, `total`, `taiXiu` (`tai` ≥ 11, `xiu` ≤ 10), `chanLe`, `triple`, `md5` |
| Xóc Đĩa Mini | `red` (0..4), `white`, `coins: 4`, `chanLe` (theo `d1 % 2` như web) |
| Keno Mini | `numbers[20]` (1..80), `count` |
| Bầu Cua Mini | `dice[3]`, `faces` (`bau`, `cua`, `tom`, `ca`, `ga`, `nai`) |
| Tài Xỉu 7 | `dice[2]`, `total`, `taiXiu` (`> 7` tài, `= 7` hòa, `< 7` xỉu), `md5` |
| Tài Xỉu 777 | như trên + `miniSlot` (`mSS`, 2 symbol) |
| Tài Xỉu Baccarat | `player[3]`, `banker[3]`, `playerTotal`, `bankerTotal`, `winner`, `natural`, `md5` |
| Aviator | `multiplier` (`odd`), `prize`, `jackpot` |
| C5 Live | `value` (`result` của provider), `state`, `cards`, `playerCards`, `bankerCards`, `multipliers`, `jackpot` |
| Sicbo Ktek | `dice[3]`, `total`, `score`, `type`, `keyR` (từ `lastGameResults.diceResult` và reveal) |
| Volta | `winner`, `proof` (`h`/`r`/session) |
| Thể Thao | chưa có kết quả trận trong feed kèo; giữ nguyên `payload` |

## Phạm vi dữ liệu

Kết quả MiniGame đến từ luồng END_GAME thật của từng plugin; `md5` là hash công khai của ván. Xóc Đĩa Mini chỉ công bố số mặt đỏ trong `d1`, nên `result` suy ra chẵn/lẻ đúng theo logic bundle web (`d1 % 2`); không suy diễn thêm mặt từng đồng xu. Bầu Cua Mini dùng eid 0..5 với 0 = Bầu.

Lần chạy `--games all` 200 giây: 20/20 game `streaming`, 0 lỗi; 19/20 game có kết quả. Game còn lại là `the-thao`: feed chỉ có kèo đấu, kết quả trận không thuộc API này nên collector giữ nguyên payload kèo.

C5 là bàn dùng chung giữa các sảnh: frame `code 100` (snapshot + `history[]`), `101` (trạng thái ván), `104` (kết quả); `106/109/114` bị bỏ qua. Ktek đọc qua eno socket.io với `client-join-game-result` / `state-updated` và giải mã `keyR`. Sport lấy bóng đá live + lịch 2 ngày; Volta lấy trạng thái mỗi 10 giây và 30 kết quả gần nhất mỗi 30 giây.

Không đưa vào registry: bàn Card/PvP (Tiến Lên, Phỏm, Xì Dách, Chắn…), MiniPoker, các bàn Live MiniGame2 (`vgmn_108/109/110`, `qs_tx-100`, `qs_xocdia-102`) vì tài khoản chưa vào được bàn hoặc plugin Live không đẩy frame kết quả qua Node; Rồng Hổ Ktek (`serviceId 3989`) và Super Baccarat Ktek (`3992`) vì provider chỉ đẩy `history`/`resultHistory`, không có frame kết quả từng ván. Đăng nhập cùng lúc ở website và collector có thể đá phiên cũ.

## Kiểm chứng

```bash
npm test
npm run check
npm run docs
```

[docs/validation.json](docs/validation.json) ghi lại lần chạy live `--games all` (20 game) với đăng nhập Chromium thật, cùng unit test. [docs/protocol.md](docs/protocol.md) mô tả handshake, khung login, subscribe, ping và các mã bản tin đã xác định từ bundle. `npm run docs` sinh lại [docs/endpoints.json](docs/endpoints.json) và [docs/validation.json](docs/validation.json) từ registry và `data/*.json`.
