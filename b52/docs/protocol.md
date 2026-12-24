# Giao thức B52 (quan sát từ website + kiểm chứng bằng Node)

Tất cả kết nối dùng `Origin: B52_URL` (mặc định `https://play.b52.promo`). Token đăng nhập là chuỗi 35 ký tự từ `login.aspx` và được dùng làm `accessToken` cho mọi socket/provider.

## 1. Đăng nhập HTTP

```
POST https://bfivegwlog.gwtenkges.com/user/login.aspx
Content-Type: application/json

{
  "username": "...", "password": "...", "app_id": "b52.promo",
  "os": "Windows", "device": "Computer", "browser": "chrome",
  "fg": "<32 hex ngẫu nhiên>", "version": "1.92.0", "aff_id": "b52"
}
```

Phản hồi: `data[0].token`, `data[0].session_id`, `data[0].id`, `data[0].username`, `data[0].fullname`, `data[0].avatar`.
Trường `fg` (fingerprint) không bắt buộc. Token hết hạn khoảng 50 phút; collector tự đăng nhập lại.

Provider eno (C5 và Ktek) đổi token B52 lấy token provider:

```
POST https://api.wsmt8g.cc/v2/auth/token/login
Content-Type: application/x-www-form-urlencoded

token=<accessToken>&device={"os":"Windows","platform":"DESKTOP_BROWSER","browser":"chrome","browserVersion":"...","language":"vi","ssid":"<32 hex>"}
```

Phản hồi `data.userId`, `data.token`.

## 2. MiniGame WebSocket

```
wss://minybordergs.weskb5gams.net/websocket
```

Khung là JSON array. Luồng:

1. Client mở socket.
2. Login: `[1,"MiniGame","","",{"agentId":"1","accessToken":"<token>","reconnect":false}]`
3. Server: `[1,true,0,"<uid>","MiniGame",null]` (false = token sai, phải refresh).
4. Subscribe từng plugin: `["6","MiniGame","<plugin>",{"cmd":<subscribe>}]`
5. Ping mỗi 5 giây: `["7","MiniGame","1",<n>]` (n tăng dần).
6. Dữ liệu: `[5,{...payload...}]`. Payload không có `gid`; collector định tuyến theo `cmdRanges`.
7. Server kết thúc phiên: `[2,...]`.

Các plugin và mã bản tin (từ bundle web, đã xác nhận bằng frame thật):

| Plugin | SUBSCRIBE | START | END (kết quả) | UPDATE |
|---|---|---|---|---|
| `taixiuPlugin` | 1005 | — | 1003, 1004 | 1005 |
| `taixiuKCBPlugin` | 2000 | 2005 | 2006 | 2007 |
| `shakeDiskPlugin` | 3000 | 3005 | 3006 | 3007 |
| `kenoPlugin` | 8000 | 8005 | 8006 | 8007 |
| `gourdCrabMiniPlugin` | 9000 | 9005 | 9006 | 9007 |
| `taixiuSevenPlugin` | 11000 | 11005 | 11006 | 11007 |
| `taixiuSevenMiniPlugin` | 12000 | 12005 | 12006 | 12007 |
| `taixiuBaccaratPlugin` | 13000 | 13005 | 13006 | 13007 |
| `aviatorPlugin` | 100000 (`f:true`) | 100005 | 100007 | 100008 |

### Trường kết quả MiniGame

| cmd | Trường | Ý nghĩa |
|---|---|---|
| 1003/1004 | `d1,d2,d3` | 3 mặt xúc xắc 1..6; tổng ≥ 11 tài, ≤ 10 xỉu |
| 2006 | `d1,d2,d3`, `md5`, `rs` | Tài Xỉu MD5; `rs` chứa `{a-b-c}` trùng xúc xắc |
| 3006 | `d1` | số mặt đỏ 0..4 (chẵn/lẻ = `d1 % 2`), `d2=d3=0` |
| 8006 | `dices[20]` | 20 số Keno 1..80 |
| 9006 | `d1,d2,d3` | eid 0..5: Bầu, Cua, Tôm, Cá, Gà, Nai; `jD` = jackpot |
| 11006 | `d1,d2`, `md5`, `rs` | tổng 2 xúc xắc; `> 7` tài, `= 7` hòa, `< 7` xỉu |
| 12006 | `d1,d2`, `mSS[2]`, `md5`, `rs` | như trên + 2 symbol mini-slot |
| 13006 | `dices.pd1..3`, `dices.bd1..3`, `md5`, `rs` | Player/Banker, `rs` dạng `{p-p-p}-P{b-b-b}` |
| 100007 | `odd` | hệ số nổ Aviator; `b` = tiền thắng, `eI.jp` = jackpot |

Mọi payload kết quả còn có `sid` (mã ván, tăng dần) và `bs` (phân bổ cược theo `eid`); collector giữ nguyên payload gốc.

Ngoài MiniGame, `result` còn được tóm tắt cho các adapter còn lại:

| Adapter | `result` |
|---|---|
| C5 (`code 104`, hoặc `101` đã có `result`) | `value` (`result` của provider), `state`, `cards`, `playerCards`, `bankerCards`, `multipliers`, `jackpot` |
| Ktek | `dice[3]`, `total`, `score`, `type`, `keyR` từ `lastGameResults.diceResult` và reveal |
| Volta | `winner`, `proof` (`h`, `r`, session) |

## 3. C5 livestream (streamingtp)

Socket observer, URL mang token provider:

```
wss://<providerHost>/ws?token=<providerToken>&tableId=<table>&gameId=<agent>
```

| Game | Host | agent | table |
|---|---|---|---|
| Rồng Hổ Live | `dragon-api.streamingtp.com` | `dt_314` | 314 |
| Xóc Đĩa Live | `xocdia-api.streamingtp.com` | `xd_77786` | 77786 |
| Xóc Đĩa Jackpot | `xocdia-api.streamingtp.com` | `xd_77785` | 77785 |
| Sicbo Live | `sicbo-api.streamingtp.com` | `sb_77783` | 77783 |
| Tài Xỉu Jackpot | `api.streamingtp.com` | `sb_77782` | 77782 |
| Bầu Cua Live | `baucua-api.streamingtp.com` | `bc_77784` | 77784 |
| Baccarat Live | `baccarat-api.streamingtp.com` | `bacca_77778` | 77778 |
| Baccarat Long Bảo | `api.streamingtp.com` | `bacca_77779` | 77779 |

Frame JSON:

- `code 100`: snapshot ván hiện tại + `history[{roundId,roundNumber,result}]`.
- `code 101`: cập nhật trạng thái mỗi giây (`state`, `timer`, `cards`, `tableBets`…). Nếu `state` kết thúc và có `result` thì phát sinh thêm sự kiện kết quả.
- `code 104`: công bố kết quả (`result`, `cards`, `multipliers`, `jackpot`…).
- `code 106/109/114`: lịch sử cược / top thắng / top tip — bỏ qua.
- Một số bàn nhận thêm request lịch sử khi mở: `211 {tableId,gameId}` và/hoặc `216 {type:"day",date:"YYYY-MM-DD"}`; `code 100` đã chứa lịch sử gần nhất nên request chỉ để giống client.

## 4. Ktek (eno socket.io)

```
wss://ws06.wsmt8g.cc/socket.io/?token=<providerToken>&sv=v5&env=portal&games=all&ssid=<ssid>&EIO=3&transport=websocket&t=<rand>
```

1. Engine.IO: server gửi `0{...sid...}`; `keyAB = sid.substring(9,13)`.
2. Server gửi `40` (namespace mặc định) hoặc `40/p-...`; collector ghi namespace hiện tại.
3. Bắt đầu: gửi `451-<n>["q52",{"p":1,"n":0}]`, `client-state-request` (wallet), rồi `client-join-game-request {serviceId,token,env:0,lang:"vi"}`.
4. Server trả `socket-info` hoặc snapshot `client-join-game-result` / `client-join-game-no-lobby-result` / `state-updated`.
5. Sau snapshot đầu, join bàn: `40/p-<tableId>?token=<token>&sv=v5,` và `40/p-<serviceId>-notify?token=<token>&sv=v5,`.
6. Frame nhị phân: byte 0 = 4; các byte sau XOR với `keyAB` (event envelope) hoặc trừ 1 mod 256 (namespace game). Collector thử cả hai chiều.
7. Heartbeat Engine.IO: `2` → `3` mỗi 10 giây.

Event đã gặp: `client-join-game-result` (snapshot bàn), `state-updated` (trạng thái bàn, đôi khi kèm `dr` reveal), `pse` (reveal `dr/key/keyR`), `client-join-game-no-lobby-result` (alias). Bàn Sicbo trả `lhr` dạng `"1,2,3:score:type"`; `cs` là trạng thái (3/4 = đã có kết quả); `rh` là lịch sử.

`serviceId`: `3996` Sicbo Phượng Hoàng (bàn duy nhất được thu). `tableId` lấy từ snapshot (`userInfo.tableId` hoặc key số 6 chữ số). Các bàn Ktek khác đã quan sát — Rồng Hổ `3989`, Super Baccarat `3992` — chỉ đẩy `history`/`resultHistory` (mã số) trong event `tsu`/`nlr`, không có object kết quả từng ván như Sicbo (`lastGameResults.diceResult`), nên không đưa vào registry.

## 5. Thể Thao và Volta

```
GET https://gali.sb21.net/setting?agentId=13            -> domains.urlHomeExposeService (feed thể thao)
GET https://gali.sb21.net/volta/setting?agentId=13      -> domains.expose (API Volta)
GET <feed>/event/get-event-market?lang=vi&agentId=13&days=2&isLive=true|false&sportId=1
GET <volta>/user/getUserByToken?token=...
GET <volta>/volta?lang=vi&agentId=13
GET <volta>/volta/history?check-total=true&fromDate=<ISO>&index=0&matchType=4&size=30&timezoneOffset=-420
```

## 6. Biến môi trường

| Biến | Mặc định | Dùng cho |
|---|---|---|
| `B52_USERNAME`, `B52_PASSWORD` | — | đăng nhập HTTP |
| `B52_URL` | `https://play.b52.promo` | Origin của mọi socket, referer provider |
| `B52_LOGIN_ORIGIN` | `https://bfivegwlog.gwtenkges.com` | endpoint `login.aspx` |
| `B52_API_ORIGIN` | `https://api.wsmt8g.cc` | provider token (C5) |
| `B52_SICBO_API` | `https://api.wsmt8g.cc` | eno token |
| `B52_SICBO_WS` | `wss://ws06.wsmt8g.cc/socket.io/` | Ktek socket |
| `B52_SESSION_FILE` | `sessions/b52-session.json` | phiên |
| `B52_DATA_DIR` | `data` | JSON/JSONL |
| `B52_GAMES` | `all` | chọn game |
| `B52_HOST`, `B52_PORT` | `127.0.0.1`, `3002` | API HTTP |
