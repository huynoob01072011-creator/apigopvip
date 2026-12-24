# Giao thức 789club

Thông tin lấy từ cấu hình distributor/acs và bundle frontend của 789club (Cocos 3.6.3) ngày 14/12/2026. Chưa có tài khoản 789club để xác nhận từng bản tin live; các endpoint/ID có thể thay đổi theo nhà cung cấp. Dữ liệu được giữ nguyên kiểu số/chuỗi từ wire.

## Đăng nhập

Project này giữ luồng đăng nhập bằng trình duyệt của bản gốc: mở `https://play.789club.hamburg/?affId=789` bằng Playwright/Chromium, nhập tài khoản trên form lobby, rồi bắt phản hồi `/auth/token`, `loginAccessToken` hoặc `/id` để lấy `accessToken`, `info`, `signature`. Trang login có thể override bằng `C789_WEB_URL`; Chromium hệ thống đặt bằng `C789_CHROMIUM_PATH`.

Website dùng `POST https://login.789club.ws/auth/token` và API `https://api.atpman.net/id`. Miền web cấu hình bằng `C789_URL` (mặc định `https://play.789club.hamburg`) chỉ dùng để đặt `Origin` cho WSS/Sicbo/Provider. API login/refresh độc lập miền web, cấu hình bằng `C789_API_ORIGIN` (mặc định `https://api.atpman.net`).

Phản hồi hợp lệ có `accessToken`, `info`, `signature`, thường có `refreshToken`, `expireIn` và `wsToken`. Làm mới bằng `GET /id?command=loginAccessToken` (Authorization: accessToken) hoặc `command=refreshToken`.

## MiniGame (Tài Xỉu 100)

MiniGame dùng JSON (`useWSJson=true`) trên `wss://ws-mini.atpman.net/websocket`. Login/ping/subscribe là mảng lệnh riêng; dữ liệu game từ server trả `[5, payload]` với `cmd` nằm trong payload, giống game native.

| Hành động | Frame |
|---|---|
| Đăng nhập | `[1,"MiniGame","","",{info,signature}]` |
| Xác nhận đăng nhập | `[1,true,...]` |
| Đăng ký dữ liệu | `[6,"MiniGame","taixiuCommonPlugin",{cmd:2100}]` |
| Ping | `[7,"Simms",sequence,0]` |
| Dữ liệu game | `[5, {cmd, ...}]` |

Tài XỉuKhôngCần dùng plugin `taixiuCommonPlugin`:

- `2100 SUBSCRIBE_INFO`: snapshot trạng thái phiên.
- `2102 BET`, `2104 GET_BET_HISTORY`.
- `2105 START_GAME`, `2107 UPDATE_BET_INFO`, `2109 SESSION_ANALYTIC`.
- `2106 CALCULATE_RESULT_MONEY`, `2116 SHOW_RESULT`: kết quả công bố.

Collector coi `2100/2105/2107/2110/2111` là snapshot và `2106/2116` là kết quả. Kết quả có thể thiếu mã phiên, nên adapter giữ mã phiên từ bản tin trạng thái trước đó. Sicbo chạy bằng Node provider client nên Tài Xỉu vẫn đọc qua WS như bình thường.

## WSS native

Khung chung của các game native (JSON):

| Hành động | Frame |
|---|---|
| Đăng nhập | `[1, zone, username, password, {info, signature, pid:4, ...}]` |
| Đăng ký dữ liệu | `[6, zone, plugin, {cmd, ...}]` |
| Dữ liệu game | `[5, payload]` |
| Ping | `[7, pingZone, sequence, 0]` |
| Vào phòng Bầu Cua | `[3, "Simms", rid, pwd]` từ phản hồi `cmd:307` |

Các game đang cấu hình:

- **Sun Phụng 506** (`ws-game.atpman.net/ironman`, zone `XGame`, plugin `SunPhungPlugin`): login có `slom:false`; subscribe `1950`. Đây là giao thức Aviator: `904` bắt đầu, `912` bắt đầu bay, `914` cập nhật hệ số `aM`, `907` kết thúc. Collector bổ sung `lastFlightRate` từ `914.aM` cuối cùng cùng mã phiên; đây là hệ số bay cuối quan sát, chưa cộng jackpot.
- **Sun Rồng 501** (`ws-game.atpman.net/dragonwheel`, zone `XGame`, plugin `DragonWheelPlugin`): subscribe `1950`, kết quả `1956/1962`.
- **Rồng Hổ 507** (`ws-game.atpman.net/dragontiger`, zone `ShakeDisk`, plugin `DragonTigerPlugin`): token qua query `?token=<wsToken>`; ping zone `Simms`. Login giữ `pid:4, subi:true, slom:false`.
- **Xóc Đĩa Con Mực 14** (`ws-xdcm.atpman.net/websocket`, zone `ShakeDisk`, plugin `SD_ConMucPlugin`): tile web "XÓC ĐĨA CON MỰC", bundle Squid `joinRoom` gửi `[6,"ShakeDisk","SD_ConMucPlugin",{cmd:1950}]`. Bốn phòng `SD_*` của bundle Tứ Linh cũ (HoangKimLong/HoaChuTuoc/HaiHuyenVu/PhongBachHo) bị server im lặng bỏ qua nên không còn dùng; `--tu-linh-room` chỉ còn `con-muc`.
- **Bầu Cua Lộc Thú 16** (`ws-xdcm.atpman.net/websocket`, zone `ShakeDisk`, plugin `BauCuaPlugin`).
- **Bầu Cua 12** (`ws-card.atpman.net/websocket`, zone `Simms`, plugin `channelPlugin`): tìm phòng bằng `cmd:307 gid:12 aid:1`, vào phòng type `3`, trạng thái `202`, cập nhật cược `1103`, kết quả xúc xắc `1104.rt`. Mã phiên lấy từ trường `d` dạng `BC...`.
- **Tài Xỉu Live 305** (`ws-taixiu-ls.atpman.net/websocket`, zone `Livestream`).
- **Xóc Đĩa Live 306** (`ws-xocdia-ls.atpman.net/websocket`, zone `Livestream`, plugin `ShakeDiskLivestreamPlugin`).

Con Mực và Lộc Thú dùng chung socket, tách dữ liệu theo `gid`. Payload của từng game khác nhau: `sid`, `sessionId`, `htr`, `gr`, `h`, `rs` hoặc các trường kết quả riêng được giữ nguyên; không ép mọi game thành ba xúc xắc.

## C5 livestream (streamingtp)

Chín bàn LIVE Creator-5 (789club và 789club dùng chung các bàn streamingtp này): Rồng Hổ Live 320, Xóc Đĩa Live (C5) 321, Sicbo Live (C5) 322, Bầu Cua Live (C5) 323, Baccarat Live (C5) 324, Tài Xỉu Jackpot (C5) 327, Baccarat Long Bảo 328, Xóc Đĩa Jackpot (C5) 329, Roulette (C5) 435. Adapter `src/c5live-client.js` nối thẳng `wss://<game>-api.streamingtp.com/ws?gameId=<agent>&tableId=<table>` (không gửi login/token; server trả dữ liệu observer). Frame JSON: `code 100` snapshot kèm `history[]`, `code 101` cập nhật trạng thái ván, `code 104` kết quả; một số bàn gửi thêm yêu cầu lịch sử `code 211/216` khi mở socket (không có reply code riêng). Các frame `106/109/114` (bets history/top winners/top tips) bị bỏ qua. Đã kiểm chứng live bằng Chromium (mở từng tile) và bằng Node trực tiếp.

## Provider HTTPS/WSS

- **Sun Thể Thao 300**: lấy token tại `https://sport.atpman.net/?command=get-token`, setting `gali.sb21.net/setting?agentId=14`, feed `wss://wssport.atpman.net/websocket`, client `789`, gửi `SUB:s:1`. Đọc bóng đá live/lịch 2 ngày qua `GET /event/get-event-market?agentId=14&days=2&isLive=...&sportId=1`.
- **Volta 313**: setting `https://gali.sb21.net/volta/setting?agentId=14`, khởi tạo `/user/getUserByToken`, API `/volta` (token ở query và header), lịch sử `/volta/history`. Phản hồi lịch sử có thể là JSON lồng trong chuỗi JSON; `0` là tổng, `1` là mảng kết quả, hàng có `10` mã phiên, `11` bên thắng, `13` proof/MD5. WSS trả event `current` với `8` mã phiên, `25` bên thắng, `29` MD5, `30` khóa mở.
- **Đá Gà 326**: `wss://cofi-ws.sportb2.com/?playerId=...`, agent domain `https://cofibeui.sportb2.com/cf-be`, agent 14. Chỉ ghi kết quả khi trạng thái `settled` và có trường thắng; thống kê cầu lưu ở `/history`.

## Sicbo 407

`ico_sicbo` (scene R3986L) chạy trên provider Socket.IO xeuigogo — cùng nền tảng với Sicbo MD5 của Sunwin nhưng gateway/service khác: API `https://api.xeuigogo.info/v2/auth/token/login` (đăng nhập bằng atpman accessToken), socket `wss://wsg02.xeuigogo.info/socket.io/`, `serviceId=3986`, bảng `39861215743193`. Event join trên gateway này là `client-join-game-no-lobby-result` (thay vì `nlr`); cập nhật bảng là `table-state-updated` (thay vì `tsu`) và mang theo `dr/key/keyR` khi reveal (thay vì `pse`). Cả `789test` và `789cl` dùng SicboClient Node (`src/sicbo-node-client.js` ở 789cl) với các event alias này; reader trình duyệt đọc `GameDirector3986` trong `src/sicbo-client.js` của 789cl được giữ làm phương án dự phòng nhưng không còn nối mặc định vì khi nhiều WS client dùng chung phiên, trang bị mất scene Sicbo.

## Che bí mật

Credential đăng nhập, token, `info`/`signature` và query `token` được che trước khi ghi dữ liệu hoặc in ra output.
