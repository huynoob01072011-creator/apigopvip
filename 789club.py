"""
789club.py — Gộp TOÀN BỘ 789Club (21 bàn) + SunHot (20 bàn) từ apitestgop.zip
Bao gồm:
  - WebSocket Mini/Card games (789-tai-xiu, sunhot-tai-xiu, xóc đĩa, bầu cua, rồng hổ, volta...)
  - Engine.IO v3 + XOR Sicbo MD5 / Tài Phú (789-sicbo-md5 serviceId 3986, sunhot-sicbo-tai-phu serviceId 3979)
  - C5 Live public WebSocket streams (Sicbo Live, Tài Xỉu Jackpot, Baccarat, Xóc Đĩa, Bầu Cua, Rồng Hổ, Roulette)
  - Session manager tự động loginAccessToken / refreshToken (đọc từ file session hoặc env, KHÔNG hardcode mật khẩu/token)
  - Flask Blueprint: /api/789club/<table>, /api/789/<table>, /api/sunhot/<table>, /api/789club/status, /api/sunhot/status
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from flask import Blueprint, jsonify, request

import algo
import storage

logger = logging.getLogger("789club_sunhot")
bp = Blueprint("c789_sunhot", __name__)

BASE_DIR = Path(__file__).resolve().parent
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/158.0.0.0 Safari/537.36"
)

# Cấu hình domain (đổi qua biến môi trường nếu domain xoay)
DEFAULT_C789_URL = os.environ.get("C789_URL", "https://play.789club.hamburg").rstrip("/")
DEFAULT_C789_API = os.environ.get("C789_API_ORIGIN", "https://api.atpman.net").rstrip("/")
DEFAULT_C789_SICBO_API = os.environ.get("C789_SICBO_API", "https://api.xeuigogo.info").rstrip("/")
DEFAULT_C789_SICBO_WS = os.environ.get("C789_SICBO_WS", "wss://wsg02.xeuigogo.info/socket.io/")

DEFAULT_SUNHOT_URL = os.environ.get("SUNHOT_URL", "https://web.sunhot1.win").rstrip("/")
DEFAULT_SUNHOT_API = os.environ.get("SUNHOT_API_ORIGIN", "https://api.caithiaxaonam.fun").rstrip("/")
DEFAULT_SUNHOT_SICBO_API = os.environ.get("SUNHOT_SICBO_API", f"{DEFAULT_SUNHOT_API}/api").rstrip("/")
DEFAULT_SUNHOT_SICBO_WS = os.environ.get("SUNHOT_SICBO_WS", DEFAULT_SUNHOT_API.replace("http", "ws", 1) + "/socket.io/")

C789_GAMES: List[Dict[str, Any]] = [
  {
    "key": "789-tai-xiu",
    "name": "789 Tài Xỉu",
    "brand": "789",
    "gameId": 100,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-mini.atpman.net/websocket",
    "zone": "MiniGame",
    "pingZone": "Simms",
    "plugin": "taixiuCommonPlugin",
    "tokenQuery": true,
    "loginUsername": "empty",
    "loginPassword": "empty",
    "loginExtra": {},
    "subscriptions": [
      {
        "cmd": 2100
      }
    ],
    "snapshotCommands": [
      2100,
      2105,
      2107,
      2110,
      2111
    ],
    "resultCommands": [
      2116,
      2106
    ]
  },
  {
    "key": "789-tai-xiu-live",
    "name": "789 Tài Xỉu Live",
    "brand": "789",
    "gameId": 305,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-taixiu-ls.atpman.net/websocket",
    "zone": "Livestream",
    "pingZone": "Livestream",
    "plugin": "TaiXiuLivestreamPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "789-sun-phung",
    "name": "789 Sun Phụng (IronMan)",
    "brand": "789",
    "gameId": 506,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-game.atpman.net/ironman",
    "zone": "XGame",
    "pingZone": "XGame",
    "plugin": "SunPhungPlugin",
    "tokenQuery": false,
    "loginExtra": {
      "pid": 4,
      "subi": true,
      "slom": false
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "789-sun-rong",
    "name": "789 Sun Rồng",
    "brand": "789",
    "gameId": 501,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-game.atpman.net/dragonwheel",
    "zone": "XGame",
    "pingZone": "XGame",
    "plugin": "DragonWheelPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true,
      "slom": false
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      1956,
      1962
    ]
  },
  {
    "key": "789-sun-rong-ho",
    "name": "789 Sun Rồng Hổ",
    "brand": "789",
    "gameId": 507,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-game.atpman.net/dragontiger",
    "zone": "ShakeDisk",
    "pingZone": "Simms",
    "plugin": "DragonTigerPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true,
      "slom": false
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "789-xoc-dia-live",
    "name": "789 Xóc Đĩa Live",
    "brand": "789",
    "gameId": 306,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-xocdia-ls.atpman.net/websocket",
    "zone": "Livestream",
    "pingZone": "Livestream",
    "plugin": "ShakeDiskLivestreamPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "789-xoc-dia-tu-linh",
    "name": "789 Xóc Đĩa Con Mực",
    "brand": "789",
    "gameId": 14,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-xdcm.atpman.net/websocket",
    "zone": "ShakeDisk",
    "pingZone": "Simms",
    "plugin": "SD_ConMucPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "789-bau-cua-loc-thu",
    "name": "789 Bầu Cua Lộc Thú",
    "brand": "789",
    "gameId": 16,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-xdcm.atpman.net/websocket",
    "zone": "ShakeDisk",
    "pingZone": "Simms",
    "plugin": "BauCuaPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "789-bau-cua",
    "name": "789 Bầu Cua",
    "brand": "789",
    "gameId": 12,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://ws-card.atpman.net/websocket",
    "zone": "Simms",
    "pingZone": "Simms",
    "plugin": "channelPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "joinRoom": true,
    "subscriptions": [
      {
        "cmd": 307,
        "gid": 12,
        "aid": 1
      }
    ],
    "snapshotCommands": [
      202
    ],
    "resultCommands": [
      1104
    ]
  },
  {
    "key": "789-c5-rong-ho-live",
    "name": "789 Rồng Hổ Live (C5)",
    "brand": "789",
    "gameId": 320,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "dt_314",
    "tableId": "314",
    "providerUrl": "wss://dragon-api.streamingtp.com/ws?gameId=dt_314&tableId=314",
    "openRequests": []
  },
  {
    "key": "789-c5-xoc-dia-live",
    "name": "789 Xóc Đĩa Live (C5)",
    "brand": "789",
    "gameId": 321,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "xd_77786",
    "tableId": "77786",
    "providerUrl": "wss://xocdia-api.streamingtp.com/ws?gameId=xd_77786&tableId=77786",
    "openRequests": [
      {
        "code": 211,
        "gameId": "xd_77786",
        "tableId": "77786"
      }
    ]
  },
  {
    "key": "789-c5-sicbo-live",
    "name": "789 Sicbo Live (C5)",
    "brand": "789",
    "gameId": 322,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "sb_77783",
    "tableId": "77783",
    "providerUrl": "wss://sicbo-api.streamingtp.com/ws?tableId=77783&gameId=sb_77783",
    "openRequests": [
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "sb_77783",
        "tableId": "77783"
      }
    ]
  },
  {
    "key": "789-c5-bau-cua-live",
    "name": "789 Bầu Cua Live (C5)",
    "brand": "789",
    "gameId": 323,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "bc_77784",
    "tableId": "77784",
    "providerUrl": "wss://baucua-api.streamingtp.com/ws?tableId=77784&gameId=bc_77784",
    "openRequests": [
      {
        "code": 211,
        "gameId": "bc_77784",
        "tableId": "77784"
      },
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "bc_77784",
        "tableId": "77784"
      }
    ]
  },
  {
    "key": "789-c5-baccarat-live",
    "name": "789 Baccarat Live (C5)",
    "brand": "789",
    "gameId": 324,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "bacca_77778",
    "tableId": "77778",
    "providerUrl": "wss://baccarat-api.streamingtp.com/ws?tableId=77778&gameId=bacca_77778",
    "openRequests": [
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "bacca_77778",
        "tableId": "77778"
      }
    ]
  },
  {
    "key": "789-c5-tai-xiu-jackpot",
    "name": "789 Tài Xỉu Jackpot (C5)",
    "brand": "789",
    "gameId": 327,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "sb_77782",
    "tableId": "77782",
    "providerUrl": "wss://api.streamingtp.com/ws?gameId=sb_77782&tableId=77782",
    "openRequests": []
  },
  {
    "key": "789-c5-baccarat-long-bao",
    "name": "789 Baccarat Long Bảo (C5)",
    "brand": "789",
    "gameId": 328,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "bacca_77779",
    "tableId": "77779",
    "providerUrl": "wss://api.streamingtp.com/ws?tableId=77779&gameId=bacca_77779",
    "openRequests": [
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "bacca_77779",
        "tableId": "77779"
      }
    ]
  },
  {
    "key": "789-c5-xoc-dia-jackpot",
    "name": "789 Xóc Đĩa Jackpot (C5)",
    "brand": "789",
    "gameId": 329,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "xd_77785",
    "tableId": "77785",
    "providerUrl": "wss://xocdia-api.streamingtp.com/ws?tableId=77785&gameId=xd_77785",
    "openRequests": [
      {
        "code": 211,
        "gameId": "xd_77785",
        "tableId": "77785"
      }
    ]
  },
  {
    "key": "789-c5-roulette-live",
    "name": "789 Roulette (C5)",
    "brand": "789",
    "gameId": 435,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "lctp_roulette_77886",
    "tableId": "77886",
    "providerUrl": "wss://roulette-bw-api.streamingtp.com/ws?tableId=77886&gameId=lctp_roulette_77886",
    "openRequests": [
      {
        "code": 211,
        "gameId": "lctp_roulette_77886",
        "tableId": "77886"
      },
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "lctp_roulette_77886",
        "tableId": "77886"
      }
    ]
  },
  {
    "key": "789-sun-the-thao",
    "name": "789 Sun Thể Thao",
    "brand": "789",
    "gameId": 300,
    "adapter": "sport",
    "snapshotCommands": [],
    "resultCommands": []
  },
  {
    "key": "789-volta",
    "name": "789 Volta",
    "brand": "789",
    "gameId": 313,
    "adapter": "volta",
    "snapshotCommands": [],
    "resultCommands": []
  },
  {
    "key": "789-sicbo-md5",
    "name": "789 Sicbo MD5 / Tài Phú",
    "brand": "789",
    "gameId": 407,
    "adapter": "sicbo",
    "snapshotCommands": [],
    "resultCommands": [],
    "serviceId": "3986",
    "providerApi": "https://api.xeuigogo.info",
    "providerSocket": "wss://wsg02.xeuigogo.info/socket.io/"
  }
]

SUNHOT_GAMES: List[Dict[str, Any]] = [
  {
    "key": "sunhot-tai-xiu",
    "name": "SUNHOT Tài Xỉu",
    "brand": "sunhot",
    "gameId": 100,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/mini",
    "zone": "MiniGame",
    "pingZone": "Simms",
    "plugin": "taixiuPlugin",
    "tokenQuery": true,
    "loginUsername": "empty",
    "loginExtra": {},
    "subscriptions": [
      {
        "cmd": 1005
      }
    ],
    "snapshotCommands": [
      1005
    ],
    "resultCommands": [
      1003,
      1004
    ]
  },
  {
    "key": "sunhot-xoc-dia-tu-linh-chu-tuoc",
    "name": "SUNHOT Xóc Đĩa Tứ Linh - Hoa Chu Tước",
    "brand": "sunhot",
    "gameId": 14,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/xocdiatulinh",
    "zone": "ShakeDisk",
    "pingZone": "Simms",
    "plugin": "SD_HoaChuTuocPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "sunhot-bau-cua",
    "name": "SUNHOT Bầu Cua",
    "brand": "sunhot",
    "gameId": 12,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/table",
    "zone": "Simms",
    "pingZone": "Simms",
    "plugin": "channelPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "joinRoom": true,
    "subscriptions": [
      {
        "cmd": 307,
        "gid": 12,
        "aid": 1
      }
    ],
    "snapshotCommands": [
      202
    ],
    "resultCommands": [
      1104
    ]
  },
  {
    "key": "sunhot-sun-lan",
    "name": "SUNHOT Lân",
    "brand": "sunhot",
    "gameId": 508,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/sunlan",
    "zone": "ShakeDisk",
    "pingZone": "Simms",
    "plugin": "QilinPlugin",
    "tokenQuery": false,
    "loginExtra": {
      "pid": 4,
      "subi": true,
      "slom": false
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "sunhot-sun-phung",
    "name": "SUNHOT Phụng",
    "brand": "sunhot",
    "gameId": 506,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/sunphung",
    "zone": "XGame",
    "pingZone": "XGame",
    "plugin": "SunPhungPlugin",
    "tokenQuery": false,
    "loginExtra": {
      "pid": 4,
      "subi": true,
      "slom": false
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "sunhot-sun-rong",
    "name": "SUNHOT Rồng",
    "brand": "sunhot",
    "gameId": 501,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/sundragon",
    "zone": "XGame",
    "pingZone": "XGame",
    "plugin": "DragonWheelPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true,
      "slom": false
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      1956,
      1962
    ]
  },
  {
    "key": "sunhot-sun-rong-ho",
    "name": "SUNHOT Rồng Hổ",
    "brand": "sunhot",
    "gameId": 507,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/rongho",
    "zone": "ShakeDisk",
    "pingZone": "Simms",
    "plugin": "DragonTigerPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true,
      "slom": false
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "sunhot-tai-xiu-live",
    "name": "SUNHOT Tài Xỉu Live",
    "brand": "sunhot",
    "gameId": 305,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/taixiulive",
    "zone": "Livestream",
    "pingZone": "Livestream",
    "plugin": "TaiXiuLivestreamPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "sunhot-xoc-dia-live",
    "name": "SUNHOT Xóc Đĩa Live",
    "brand": "sunhot",
    "gameId": 306,
    "adapter": "ws",
    "encoding": "json",
    "url": "wss://api.caithiaxaonam.fun/ws/xocdialive",
    "zone": "Livestream",
    "pingZone": "Livestream",
    "plugin": "ShakeDiskLivestreamPlugin",
    "tokenQuery": true,
    "loginExtra": {
      "pid": 4,
      "subi": true
    },
    "subscriptions": [
      {
        "cmd": 1950
      }
    ],
    "snapshotCommands": [
      1950,
      202
    ],
    "resultCommands": [
      907,
      1956
    ]
  },
  {
    "key": "sunhot-sicbo-tai-phu",
    "name": "SUNHOT Sicbo Tài Phú",
    "brand": "sunhot",
    "gameId": 407,
    "adapter": "sicbo",
    "encoding": "json",
    "snapshotCommands": [
      "table"
    ],
    "resultCommands": [
      "pse"
    ],
    "serviceId": "3979"
  },
  {
    "key": "sunhot-volta",
    "name": "SUNHOT Volta",
    "brand": "sunhot",
    "gameId": 313,
    "adapter": "volta",
    "encoding": "json",
    "snapshotCommands": [
      "event"
    ],
    "resultCommands": [
      "event"
    ]
  },
  {
    "key": "sunhot-c5-rong-ho-live",
    "name": "SUNHOT Rồng Hổ Live (C5)",
    "brand": "sunhot",
    "gameId": 320,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "dt_314",
    "tableId": "314",
    "providerUrl": "wss://dragon-api.streamingtp.com/ws?gameId=dt_314&tableId=314",
    "openRequests": []
  },
  {
    "key": "sunhot-c5-xoc-dia-live",
    "name": "SUNHOT Xóc Đĩa Live (C5)",
    "brand": "sunhot",
    "gameId": 321,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "xd_77786",
    "tableId": "77786",
    "providerUrl": "wss://xocdia-api.streamingtp.com/ws?gameId=xd_77786&tableId=77786",
    "openRequests": [
      {
        "code": 211,
        "gameId": "xd_77786",
        "tableId": "77786"
      }
    ]
  },
  {
    "key": "sunhot-c5-sicbo-live",
    "name": "SUNHOT Sicbo Live (C5)",
    "brand": "sunhot",
    "gameId": 322,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "sb_77783",
    "tableId": "77783",
    "providerUrl": "wss://sicbo-api.streamingtp.com/ws?gameId=sb_77783&tableId=77783",
    "openRequests": [
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "sb_77783",
        "tableId": "77783"
      }
    ]
  },
  {
    "key": "sunhot-c5-bau-cua-live",
    "name": "SUNHOT Bầu Cua Live (C5)",
    "brand": "sunhot",
    "gameId": 323,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "bc_77784",
    "tableId": "77784",
    "providerUrl": "wss://baucua-api.streamingtp.com/ws?gameId=bc_77784&tableId=77784",
    "openRequests": [
      {
        "code": 211,
        "gameId": "bc_77784",
        "tableId": "77784"
      },
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "bc_77784",
        "tableId": "77784"
      }
    ]
  },
  {
    "key": "sunhot-c5-baccarat-live",
    "name": "SUNHOT Baccarat Live (C5)",
    "brand": "sunhot",
    "gameId": 324,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "bacca_77778",
    "tableId": "77778",
    "providerUrl": "wss://baccarat-api.streamingtp.com/ws?gameId=bacca_77778&tableId=77778",
    "openRequests": [
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "bacca_77778",
        "tableId": "77778"
      }
    ]
  },
  {
    "key": "sunhot-c5-tai-xiu-jackpot",
    "name": "SUNHOT Tài Xỉu Jackpot (C5)",
    "brand": "sunhot",
    "gameId": 327,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "sb_77782",
    "tableId": "77782",
    "providerUrl": "wss://sicbo-api.streamingtp.com/ws?gameId=sb_77782&tableId=77782",
    "openRequests": []
  },
  {
    "key": "sunhot-c5-baccarat-long-bao",
    "name": "SUNHOT Baccarat Long Bảo (C5)",
    "brand": "sunhot",
    "gameId": 328,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "bacca_77779",
    "tableId": "77779",
    "providerUrl": "wss://baccarat-api.streamingtp.com/ws?gameId=bacca_77779&tableId=77779",
    "openRequests": [
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "bacca_77779",
        "tableId": "77779"
      }
    ]
  },
  {
    "key": "sunhot-c5-xoc-dia-jackpot",
    "name": "SUNHOT Xóc Đĩa Jackpot (C5)",
    "brand": "sunhot",
    "gameId": 329,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "xd_77785",
    "tableId": "77785",
    "providerUrl": "wss://xocdia-api.streamingtp.com/ws?gameId=xd_77785&tableId=77785",
    "openRequests": [
      {
        "code": 211,
        "gameId": "xd_77785",
        "tableId": "77785"
      }
    ]
  },
  {
    "key": "sunhot-c5-roulette-live",
    "name": "SUNHOT Roulette (C5)",
    "brand": "sunhot",
    "gameId": 435,
    "adapter": "c5live",
    "snapshotCommands": [
      100,
      101
    ],
    "resultCommands": [
      104
    ],
    "providerGameId": "lctp_roulette_77886",
    "tableId": "77886",
    "providerUrl": "wss://roulette-bw-api.streamingtp.com/ws?gameId=lctp_roulette_77886&tableId=77886",
    "openRequests": [
      {
        "code": 211,
        "gameId": "lctp_roulette_77886",
        "tableId": "77886"
      },
      {
        "code": 216,
        "type": "day",
        "date": "TODAY",
        "gameId": "lctp_roulette_77886",
        "tableId": "77886"
      }
    ]
  }
]

ALL_GAMES: Dict[str, Dict[str, Any]] = {g["key"]: g for g in (C789_GAMES + SUNHOT_GAMES)}
GAME_KEYS_789: List[str] = [g["key"] for g in C789_GAMES]
GAME_KEYS_SUNHOT: List[str] = [g["key"] for g in SUNHOT_GAMES]

_status_lock = threading.Lock()
_status_map: Dict[str, Dict[str, Any]] = {}
_seen_sessions: Dict[str, set] = {}
_started = False
_stop_event = threading.Event()


def _set_status(key: str, status: str, error: Optional[str] = None) -> None:
    with _status_lock:
        entry = _status_map.setdefault(key, {"key": key, "name": ALL_GAMES.get(key, {}).get("name", key)})
        entry["status"] = status
        entry["error"] = error
        entry["updated_at"] = datetime.now(timezone.utc).isoformat()


def _record_row(key: str, phien: Any, dice: Optional[List[int]] = None, total: Optional[int] = None,
                ket_qua: str = "", md5_val: str = "") -> bool:
    try:
        phien_int = int(phien)
    except (TypeError, ValueError):
        return False
    with _status_lock:
        seen = _seen_sessions.setdefault(key, set())
        if phien_int in seen:
            return False
        seen.add(phien_int)
        if len(seen) > 1000:
            # Giữ lại 500 phiên gần nhất
            keep = sorted(seen)[-500:]
            _seen_sessions[key] = set(keep)

    if dice and len(dice) == 3 and total is None:
        total = sum(int(x) for x in dice)
    if not ket_qua and total is not None:
        ket_qua = "Tài" if int(total) >= 11 else "Xỉu"

    rows = storage.load(key)
    if not isinstance(rows, list):
        rows = []
    if any(str(r.get("phien")) == str(phien_int) for r in rows[:30]):
        return False

    row: Dict[str, Any] = {
        "phien": phien_int,
        "ket_qua": ket_qua,
        "last_update": datetime.now(timezone.utc).isoformat(),
    }
    if dice and len(dice) == 3:
        row["xuc_xac"] = [int(x) for x in dice]
        row["tong"] = int(total if total is not None else sum(int(x) for x in dice))
    if md5_val:
        row["md5"] = md5_val

    rows.insert(0, row)
    rows.sort(key=lambda x: int(x.get("phien", 0)) if str(x.get("phien", "")).isdigit() else 0, reverse=True)
    storage.save(key, rows[:200])
    return True


def _unwrap_auth(val: Any) -> Optional[Dict[str, Any]]:
    cur = val
    for _ in range(5):
        if not isinstance(cur, dict):
            return None
        if cur.get("accessToken") and cur.get("info") and cur.get("signature"):
            return cur
        cur = cur.get("data")
    return None


class BrandSession:
    """Quản lý session (load từ JSON file hoặc env, tự refresh qua loginAccessToken / refreshToken)."""

    def __init__(self, brand: str, api_base: str, origin: str, session_file: Path, env_token_key: str) -> None:
        self.brand = brand
        self.api_base = api_base.rstrip("/")
        self.origin = origin.rstrip("/")
        self.session_file = session_file
        self.env_token_key = env_token_key
        self._lock = threading.Lock()
        self.auth: Optional[Dict[str, Any]] = None
        self._load()

    def _load(self) -> None:
        if self.session_file.exists():
            try:
                raw = json.loads(self.session_file.read_text(encoding="utf-8"))
                self.auth = _unwrap_auth(raw)
            except Exception as exc:
                logger.warning("[%s] Không đọc được %s: %s", self.brand, self.session_file.name, exc)

    def _save(self) -> None:
        if not self.auth:
            return
        try:
            tmp = self.session_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.auth, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.session_file)
        except Exception:
            pass

    @property
    def token(self) -> str:
        env_tok = os.environ.get(self.env_token_key, "").strip()
        if env_tok:
            return env_tok
        return str((self.auth or {}).get("accessToken") or "")

    @property
    def ws_token(self) -> str:
        a = self.auth or {}
        info = a.get("info") if isinstance(a.get("info"), dict) else {}
        return str(a.get("wsToken") or info.get("wsToken") or self.token)

    @property
    def username(self) -> str:
        info = (self.auth or {}).get("info")
        return str(info.get("username") or "") if isinstance(info, dict) else ""

    def login_options(self, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        a = self.auth or {}
        out = {
            "info": json.dumps(a.get("info") or {}, separators=(",", ":"), ensure_ascii=False),
            "signature": str(a.get("signature") or ""),
        }
        if extra:
            out.update(extra)
        return out

    def refresh(self, force: bool = False) -> bool:
        with self._lock:
            if not self.auth:
                self._load()
            if not self.auth and not self.token:
                return False
            exp = int((self.auth or {}).get("expireIn") or 0)
            now_ms = int(time.time() * 1000)
            if not force and exp > now_ms + 60_000:
                return True
            headers = {
                "Accept": "application/json",
                "Origin": self.origin,
                "Referer": f"{self.origin}/",
                "User-Agent": USER_AGENT,
            }
            if self.token:
                headers["Authorization"] = self.token
            try:
                r = requests.get(f"{self.api_base}/id?command=loginAccessToken", headers=headers, timeout=20)
                if r.ok:
                    unwrapped = _unwrap_auth(r.json())
                    if unwrapped:
                        self.auth = unwrapped
                        self._save()
                        return True
            except Exception:
                pass
            rt = (self.auth or {}).get("refreshToken") or (
                ((self.auth or {}).get("info") or {}).get("refreshToken")
                if isinstance((self.auth or {}).get("info"), dict)
                else ""
            )
            if rt:
                try:
                    u = f"{self.api_base}/id?command=refreshToken&refreshToken={urllib.parse.quote(str(rt))}"
                    r = requests.get(u, headers=headers, timeout=20)
                    if r.ok:
                        d = r.json()
                        new_tok = ((d.get("data") or {}).get("accessToken") if isinstance(d, dict) else None)
                        if new_tok:
                            headers["Authorization"] = new_tok
                            r2 = requests.get(f"{self.api_base}/id?command=loginAccessToken", headers=headers, timeout=20)
                            if r2.ok:
                                unwrapped = _unwrap_auth(r2.json())
                                if unwrapped:
                                    self.auth = unwrapped
                                    self._save()
                                    return True
                except Exception:
                    pass
            return bool(self.token)


C789_SESSION = BrandSession(
    "789club",
    DEFAULT_C789_API,
    DEFAULT_C789_URL,
    Path(os.environ.get("C789_SESSION_FILE", str(BASE_DIR / "789club_session.json"))),
    "C789_ACCESS_TOKEN",
)

SUNHOT_SESSION = BrandSession(
    "sunhot",
    f"{DEFAULT_SUNHOT_API}/api",
    DEFAULT_SUNHOT_URL,
    Path(os.environ.get("SUNHOT_SESSION_FILE", str(BASE_DIR / "sunhot_session.json"))),
    "SUNHOT_ACCESS_TOKEN",
)


# ===================== XỬ LÝ DICE / RESULT CHUNG =====================

def _extract_dice_from_obj(obj: Any) -> Optional[Tuple[Optional[int], List[int], str]]:
    if not isinstance(obj, dict):
        return None
    phien = obj.get("sid") or obj.get("phien") or obj.get("gn") or obj.get("session") or obj.get("sessionId") or obj.get("rId")
    # Kiểm tra d1, d2, d3
    d1, d2, d3 = obj.get("d1"), obj.get("d2"), obj.get("d3")
    if d1 is not None and d2 is not None and d3 is not None:
        try:
            dice = [int(d1), int(d2), int(d3)]
            total = sum(dice)
            return (int(phien) if phien is not None else None, dice, "Tài" if total >= 11 else "Xỉu")
        except (TypeError, ValueError):
            pass
    # Kiểm tra mảng dices / dice / xuc_xac
    arr = obj.get("dices") or obj.get("dice") or obj.get("xuc_xac") or obj.get("rs")
    if isinstance(arr, list) and len(arr) == 3:
        try:
            dice = [int(x) for x in arr]
            total = sum(dice)
            return (int(phien) if phien is not None else None, dice, "Tài" if total >= 11 else "Xỉu")
        except (TypeError, ValueError):
            pass
    # Kiểm tra dr / lhr dạng "2,3,1:6:X"
    for k in ("dr", "lhr", "diceResult"):
        val = obj.get(k)
        if isinstance(val, str) and "," in val:
            parts = [p.strip() for p in val.split(":", 1)[0].split(",") if p.strip()]
            if len(parts) == 3:
                try:
                    dice = [int(x) for x in parts]
                    total = sum(dice)
                    return (int(phien) if phien is not None else None, dice, "Tài" if total >= 11 else "Xỉu")
                except ValueError:
                    pass
    return None


def _xor_encode(obj: Dict[str, Any], key_ab: str) -> bytes:
    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    k = key_ab.encode("utf-8")
    out = bytearray(1 + len(raw))
    out[0] = 4
    for i, b in enumerate(raw):
        out[i + 1] = b ^ k[i % len(k)]
    return bytes(out)


def _xor_decode(buf: bytes, key_ab: Optional[str], prefer_table: bool = False) -> Optional[Dict[str, Any]]:
    if not buf or len(buf) < 3 or buf[0] != 4:
        return None
    payload = buf[1:]
    modes = ("table", "global") if prefer_table else ("global", "table")
    for mode in modes:
        if mode == "global":
            if not key_ab:
                continue
            k = key_ab.encode("utf-8")
            dec = bytes(b ^ k[i % len(k)] for i, b in enumerate(payload))
        else:
            dec = bytes((b - 1) & 0xFF for b in payload)
        try:
            obj = json.loads(dec.decode("utf-8"))
            if isinstance(obj, dict) and isinstance(obj.get("da"), dict) and obj["da"].get("ev"):
                return obj
        except Exception:
            continue
    return None


# ===================== COLLECTORS =====================

async def _run_c5_live(game: Dict[str, Any]) -> None:
    import websockets  # type: ignore

    key = game["key"]
    url = game.get("providerUrl")
    if not url:
        return
    origin = DEFAULT_C789_URL if key.startswith("789-") else DEFAULT_SUNHOT_URL
    while not _stop_event.is_set():
        try:
            _set_status(key, "connecting")
            async with websockets.connect(
                url,
                extra_headers={"Origin": origin, "User-Agent": USER_AGENT},
                max_size=10 * 1024 * 1024,
                open_timeout=20,
            ) as ws:
                _set_status(key, "connected")
                today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                for req in game.get("openRequests") or []:
                    payload = {k: (today if v == "TODAY" else v) for k, v in req.items()}
                    await ws.send(json.dumps(payload, separators=(",", ":")))
                async for msg in ws:
                    if _stop_event.is_set():
                        break
                    try:
                        data = json.loads(msg) if isinstance(msg, str) else None
                    except Exception:
                        continue
                    if not isinstance(data, dict):
                        continue
                    extracted = _extract_dice_from_obj(data) or _extract_dice_from_obj(data.get("data"))
                    if extracted and extracted[0] is not None:
                        _record_row(key, extracted[0], extracted[1], sum(extracted[1]), extracted[2])
                    elif isinstance(data.get("result"), dict):
                        r = data["result"]
                        phien = data.get("roundId") or data.get("session") or r.get("roundId") or r.get("session")
                        res_str = str(r.get("outcome") or r.get("winner") or r.get("value") or "")
                        if phien and res_str:
                            _record_row(key, phien, ket_qua=res_str)
        except Exception as exc:
            _set_status(key, "error", str(exc)[:180])
        await asyncio.sleep(10)


async def _run_sicbo_game(game: Dict[str, Any], session: BrandSession, api_url: str, ws_url: str, origin: str) -> None:
    import websockets  # type: ignore

    key = game["key"]
    service_id = str(game.get("serviceId") or "3986")
    while not _stop_event.is_set():
        try:
            if not session.refresh():
                _set_status(key, "waiting_session", f"Cần file {session.session_file.name} hoặc env {session.env_token_key}")
                await asyncio.sleep(30)
                continue
            token = session.token
            ssid = os.urandom(16).hex()
            device = json.dumps({
                "os": "Windows", "osVersion": "", "platform": "DESKTOP_BROWSER",
                "browser": "chrome", "browserVersion": "158.0.0.0", "language": "en", "ssid": ssid,
            }, separators=(",", ":"))
            _set_status(key, "connecting")
            login_endpoint = f"{api_url.rstrip('/')}/v2/auth/token/login" if not api_url.rstrip("/").endswith("/api") else f"{api_url.rstrip('/')}/auth/token/login"
            resp = await asyncio.to_thread(
                requests.post,
                login_endpoint,
                data={"token": token, "device": device},
                headers={"Accept": "application/json", "Referer": f"{origin}/", "Origin": origin, "User-Agent": USER_AGENT},
                timeout=20,
            )
            inner = (resp.json().get("data") if resp.ok else None) or {}
            user_id = inner.get("userId")
            prov_token = inner.get("token") or token
            if not user_id:
                raise RuntimeError(f"Provider login rejected (HTTP {resp.status_code})")
            t_param = re.sub(r"[^A-Za-z0-9]", "", base64.b64encode(os.urandom(4)).decode("ascii"))[:7] or "a1b2c3d"
            q = urllib.parse.urlencode({
                "token": prov_token, "sv": "v5", "env": "portal", "games": "all",
                "ssid": ssid, "EIO": "3", "transport": "websocket", "t": t_param,
            })
            ws_target = f"{ws_url}{'&' if '?' in ws_url else '?'}{q}"
            async with websockets.connect(
                ws_target,
                extra_headers={"Origin": origin, "User-Agent": USER_AGENT},
                max_size=20 * 1024 * 1024,
                open_timeout=20,
            ) as ws:
                _set_status(key, "authenticating")
                key_ab: Optional[str] = None
                q52 = 1
                joined = False
                startup_sent = False
                last_ns = ""
                table_id: Optional[str] = None
                current_gn: Optional[int] = None
                current_md5 = ""

                async def send_q52() -> None:
                    nonlocal q52
                    await ws.send(f'451-{q52}["q52",{"p":1,"n":0}]')
                    q52 += 1

                async def send_env(ev: str, payload: Dict[str, Any]) -> None:
                    if not key_ab:
                        return
                    await ws.send(_xor_encode({"id": os.urandom(16).hex(), "da": {"ev": ev, "da": payload, "v": 1}}, key_ab))

                async def heartbeat() -> None:
                    while not _stop_event.is_set():
                        await asyncio.sleep(10)
                        await ws.send("2")

                hb = asyncio.create_task(heartbeat())
                try:
                    async for msg in ws:
                        if _stop_event.is_set():
                            break
                        if isinstance(msg, bytes):
                            prefer_tbl = bool(re.match(rf"^/p-{re.escape(service_id)}", last_ns))
                            decoded = _xor_decode(msg, key_ab, prefer_table=prefer_tbl)
                            if not decoded:
                                continue
                            ev = decoded["da"].get("ev")
                            pl = decoded["da"].get("da")
                            if not isinstance(pl, dict):
                                continue
                            if ev in ("nlr", "tsu", "client-join-game-no-lobby-result", "table-state-updated"):
                                ui = pl.get("userInfo") if isinstance(pl.get("userInfo"), dict) else {}
                                tid = ui.get("tableId") or next((k for k in pl.keys() if re.match(r"^\d{6,}$", str(k))), table_id)
                                if tid:
                                    table_id = str(tid)
                                tbl = pl.get(table_id or "") or pl.get(str(user_id)) or next(
                                    (v for v in pl.values() if isinstance(v, dict) and ("gn" in v or "cs" in v)), pl
                                )
                                if isinstance(tbl, dict):
                                    if tbl.get("gn"):
                                        current_gn = int(tbl["gn"])
                                    if tbl.get("md5"):
                                        current_md5 = str(tbl["md5"])
                                    st = str(tbl.get("cs") or "").split(":")[0]
                                    if st in ("3", "4") and tbl.get("lhr"):
                                        ex = _extract_dice_from_obj({"lhr": tbl.get("lhr"), "gn": current_gn})
                                        if ex and ex[0] is not None:
                                            _record_row(key, ex[0], ex[1], sum(ex[1]), ex[2], current_md5)
                                    if ev in ("nlr", "client-join-game-no-lobby-result") and not joined and table_id:
                                        joined = True
                                        await send_q52()
                                        await ws.send(f"40/p-{table_id}?token={prov_token}&sv=v5,")
                                        await ws.send(f"40/p-{service_id}-notify?token={prov_token}&sv=v5,")
                                        _set_status(key, "connected")
                            if ev in ("pse", "table-state-updated") and pl.get("dr"):
                                ex = _extract_dice_from_obj({"dr": pl.get("dr"), "gn": current_gn})
                                if ex and ex[0] is not None:
                                    _record_row(key, ex[0], ex[1], sum(ex[1]), ex[2], current_md5)
                            continue
                        text = str(msg)
                        if text == "2":
                            await ws.send("3")
                        elif text.startswith("0"):
                            try:
                                hs = json.loads(text[1:])
                                if hs.get("sid"):
                                    key_ab = str(hs["sid"])[9:13]
                            except Exception:
                                pass
                        elif text.startswith("45"):
                            m = re.match(r"^45\d+-(?:\d+-)?(/p-[^,]+)", text)
                            last_ns = m.group(1) if m else ""
                        elif text.startswith("42["):
                            try:
                                arr = json.loads(text[2:])
                            except Exception:
                                continue
                            if isinstance(arr, list) and len(arr) >= 2 and arr[0] == "socket-info" and isinstance(arr[1], dict) and arr[1].get("sId"):
                                key_ab = str(arr[1]["sId"])[9:13]
                                if not startup_sent:
                                    startup_sent = True
                                    await send_q52()
                                    await asyncio.sleep(0.1)
                                    await send_env("client-state-request", {
                                        "serviceId": "wallet-service-id", "objectId": user_id,
                                        "stateType": "wallet-type", "token": prov_token, "commandId": os.urandom(16).hex(),
                                    })
                                    await asyncio.sleep(0.6)
                                    await send_q52()
                                    await send_env("client-join-game-request", {
                                        "serviceId": service_id, "token": prov_token, "env": 0, "lang": "vi",
                                        "commandId": os.urandom(16).hex(),
                                    })
                finally:
                    hb.cancel()
        except Exception as exc:
            _set_status(key, "error", str(exc)[:180])
        await asyncio.sleep(10)


async def _run_standard_ws_game(game: Dict[str, Any], session: BrandSession, origin: str) -> None:
    import websockets  # type: ignore

    key = game["key"]
    base_url = game.get("url")
    if not base_url:
        return
    while not _stop_event.is_set():
        try:
            if not session.refresh():
                _set_status(key, "waiting_session", f"Cần file {session.session_file.name} hoặc env {session.env_token_key}")
                await asyncio.sleep(30)
                continue
            target = base_url
            if game.get("tokenQuery") and session.ws_token:
                target = f"{base_url}{'&' if '?' in base_url else '?'}token={urllib.parse.quote(session.ws_token)}"
            _set_status(key, "connecting")
            async with websockets.connect(
                target,
                extra_headers={"Origin": origin, "User-Agent": USER_AGENT},
                max_size=10 * 1024 * 1024,
                open_timeout=20,
            ) as ws:
                uname = "" if game.get("loginUsername") == "empty" else session.username
                login_frame = [1, game.get("zone", "MiniGame"), uname, "", session.login_options(game.get("loginExtra"))]
                await ws.send(json.dumps(login_frame, separators=(",", ":")))
                logged_in = False
                ping_idx = 0

                async def pinger() -> None:
                    nonlocal ping_idx
                    while not _stop_event.is_set():
                        await asyncio.sleep(5)
                        if logged_in:
                            ping_idx += 1
                            await ws.send(json.dumps([7, game.get("pingZone") or game.get("zone", "MiniGame"), ping_idx, 0]))

                pt = asyncio.create_task(pinger())
                try:
                    async for msg in ws:
                        if _stop_event.is_set():
                            break
                        try:
                            frame = json.loads(msg) if isinstance(msg, str) else None
                        except Exception:
                            continue
                        if not isinstance(frame, list) or len(frame) < 2:
                            continue
                        if frame[0] == 1:
                            if frame[1] is True:
                                logged_in = True
                                _set_status(key, "connected")
                                for sub in game.get("subscriptions") or []:
                                    await ws.send(json.dumps([6, game.get("zone", "MiniGame"), game.get("plugin", ""), sub]))
                            else:
                                _set_status(key, "auth_retry", "Token bị từ chối, thử refresh lại")
                                session.refresh(force=True)
                                break
                        elif frame[0] in (5, 6) and isinstance(frame[1], dict):
                            ex = _extract_dice_from_obj(frame[1])
                            if ex and ex[0] is not None:
                                _record_row(key, ex[0], ex[1], sum(ex[1]), ex[2])
                finally:
                    pt.cancel()
        except Exception as exc:
            _set_status(key, "error", str(exc)[:180])
        await asyncio.sleep(10)


def _worker_loop() -> None:
    async def run_all() -> None:
        tasks = []
        for g in C789_GAMES:
            ad = g.get("adapter")
            if ad == "c5live":
                tasks.append(asyncio.create_task(_run_c5_live(g)))
            elif ad == "sicbo":
                tasks.append(asyncio.create_task(_run_sicbo_game(
                    g, C789_SESSION, g.get("providerApi") or DEFAULT_C789_SICBO_API,
                    g.get("providerSocket") or DEFAULT_C789_SICBO_WS, DEFAULT_C789_URL,
                )))
            elif ad == "ws":
                tasks.append(asyncio.create_task(_run_standard_ws_game(g, C789_SESSION, DEFAULT_C789_URL)))
        for g in SUNHOT_GAMES:
            ad = g.get("adapter")
            if ad == "c5live":
                tasks.append(asyncio.create_task(_run_c5_live(g)))
            elif ad == "sicbo":
                tasks.append(asyncio.create_task(_run_sicbo_game(
                    g, SUNHOT_SESSION, DEFAULT_SUNHOT_SICBO_API,
                    DEFAULT_SUNHOT_SICBO_WS, DEFAULT_SUNHOT_URL,
                )))
            elif ad == "ws":
                tasks.append(asyncio.create_task(_run_standard_ws_game(g, SUNHOT_SESSION, DEFAULT_SUNHOT_URL)))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    try:
        asyncio.run(run_all())
    except Exception as exc:
        logger.error("[789club/sunhot] Worker lỗi: %s", exc)


def start_background() -> None:
    global _started
    if _started:
        return
    _started = True
    _stop_event.clear()
    t = threading.Thread(target=_worker_loop, name="C789SunHotWorker", daemon=True)
    t.start()
    logger.info("✅ Đã khởi động worker 789club (%d bàn) + sunhot (%d bàn)", len(C789_GAMES), len(SUNHOT_GAMES))


def get_status(brand: Optional[str] = None) -> Dict[str, Any]:
    with _status_lock:
        if brand == "789club":
            items = {k: v for k, v in _status_map.items() if k.startswith("789-")}
        elif brand == "sunhot":
            items = {k: v for k, v in _status_map.items() if k.startswith("sunhot-")}
        else:
            items = dict(_status_map)
    return {"count": len(items), "games": items}


# ===================== FLASK ROUTES =====================

def _resolve_table_key(brand_prefix: str, table: str) -> str:
    t = table.lower().strip().replace("_", "-")
    aliases = {
        "tx": f"{brand_prefix}-tai-xiu",
        "taixiu": f"{brand_prefix}-tai-xiu",
        "tai-xiu": f"{brand_prefix}-tai-xiu",
        "taixiulive": f"{brand_prefix}-tai-xiu-live",
        "sicbo": f"{brand_prefix}-sicbo-md5" if brand_prefix == "789" else f"{brand_prefix}-sicbo-tai-phu",
        "sicbomd5": f"{brand_prefix}-sicbo-md5",
        "sicbotaiphu": f"{brand_prefix}-sicbo-tai-phu",
        "sicbo-tai-phu": f"{brand_prefix}-sicbo-tai-phu",
        "sicbolive": f"{brand_prefix}-c5-sicbo-live",
        "c5-sicbo": f"{brand_prefix}-c5-sicbo-live",
        "txjackpot": f"{brand_prefix}-c5-tai-xiu-jackpot",
        "baucua": f"{brand_prefix}-bau-cua",
        "xocdia": f"{brand_prefix}-xoc-dia-live",
        "xocdialive": f"{brand_prefix}-xoc-dia-live",
        "rongho": f"{brand_prefix}-c5-rong-ho-live",
        "baccarat": f"{brand_prefix}-c5-baccarat-live",
        "roulette": f"{brand_prefix}-c5-roulette-live",
    }
    return aliases.get(t, t if t.startswith(f"{brand_prefix}-") else f"{brand_prefix}-{t}")


@bp.route("/api/789club/status", methods=["GET"])
@bp.route("/api/789/status", methods=["GET"])
def api_789_status():
    return jsonify(get_status("789club"))


@bp.route("/api/sunhot/status", methods=["GET"])
def api_sunhot_status():
    return jsonify(get_status("sunhot"))


@bp.route("/api/789club/<table>", methods=["GET"])
@bp.route("/api/789/<table>", methods=["GET"])
def api_789_table(table: str):
    limit = int(request.args.get("limit", 10))
    key = _resolve_table_key("789", table)
    return jsonify(algo.format_simple_history(storage.load(key), limit=limit))


@bp.route("/api/sunhot/<table>", methods=["GET"])
def api_sunhot_table(table: str):
    limit = int(request.args.get("limit", 10))
    key = _resolve_table_key("sunhot", table)
    return jsonify(algo.format_simple_history(storage.load(key), limit=limit))
