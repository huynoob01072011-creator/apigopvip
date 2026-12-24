const common={ adapter:'ws', encoding:'json', tokenQuery:true, loginExtra:{pid:4,subi:true}, pingZone:'Simms', historyCommands:[] };
const game=(key,name,gameId,url,zone,plugin,extra={})=>({...common,key,name,gameId,url,zone,plugin,subscriptions:[{cmd:1950}],snapshotCommands:[1950,202],resultCommands:[907,1956],...extra});
export const games=[
 game('tai-xiu','Tài Xỉu',null,'wss://websocket.azhkthg1.net/wsbinary','MiniGame','taixiuPlugin',{encoding:'msgpack',loginExtra:{},loginUsername:'empty',subscriptions:[{cmd:1005}],snapshotCommands:[1005],resultCommands:[1003,1004]}),
 game('tai-xiu-live','Tài Xỉu Live',305,'wss://ws-taixiu-ls.azhkthg1.com/websocket','Livestream','TaiXiuLivestreamPlugin',{pingZone:'Livestream'}),
 game('sun-phung','Sun Phụng',506,'wss://xgame.azhkthg1.net/sunphung','XGame','SunPhungPlugin',{tokenQuery:false,loginExtra:{pid:4,subi:true,slom:false},pingZone:'XGame'}),
 game('sun-lan','Sun Lân',508,'wss://xgame.azhkthg1.net/qilin','ShakeDisk','QilinPlugin',{tokenQuery:false,loginExtra:{pid:4,subi:true,slom:false}}),
 game('sun-rong','Sun Rồng',501,'wss://xgame.azhkthg1.net/sunrong','XGame','DragonWheelPlugin',{loginExtra:{pid:4,subi:true,slom:false},pingZone:'XGame',resultCommands:[1956,1962]}),
 game('sun-rong-ho','Sun Rồng Hổ',507,'wss://xgame.azhkthg1.net/dragon-tiger','ShakeDisk','DragonTigerPlugin',{loginExtra:{pid:4,subi:true,slom:false}}),
 game('xoc-dia-live','Xóc Đĩa Live',306,'wss://ws-xocdia-ls.azhkthg1.com/websocket','Livestream','ShakeDiskLivestreamPlugin',{pingZone:'Livestream'}),
 game('xoc-dia-tu-linh','Xóc Đĩa Tứ Linh - Hoàng Kim Long',14,'wss://xdtl.azhkthg1.net/websocket','ShakeDisk','SD_HoangKimLongPlugin'),
 game('bau-cua-loc-thu','Bầu Cua Lộc Thú',16,'wss://xdtl.azhkthg1.net/websocket','ShakeDisk','BauCuaPlugin'),
 game('bau-cua','Bầu Cua',12,'wss://wscard.azhkthg1.net/websocket3','Simms','channelPlugin',{subscriptions:[{cmd:307,gid:12,aid:1}],joinRoom:true,snapshotCommands:[202],resultCommands:[1104]}),
 // Creator-5 live-stream tables (streamingtp platform; Sunwin and 789club
 // share these tables). Observer socket: ws?gameId=<agent>&tableId=<table>,
 // no login frame/token. Constants captured in Chromium per lobby tile.
 {key:'c5-rong-ho-live',name:'Rồng Hổ Live (C5)',gameId:320,adapter:'c5live',providerGameId:'dt_314',tableId:'314',providerUrl:'wss://dragon-api.streamingtp.com/ws?gameId=dt_314&tableId=314',openRequests:[],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'c5-xoc-dia-live',name:'Xóc Đĩa Live (C5)',gameId:321,adapter:'c5live',providerGameId:'xd_77786',tableId:'77786',providerUrl:'wss://xocdia-api.streamingtp.com/ws?gameId=xd_77786&tableId=77786',openRequests:[{code:211,gameId:'xd_77786',tableId:'77786'}],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'c5-sicbo-live',name:'Sicbo Live (C5)',gameId:322,adapter:'c5live',providerGameId:'sb_77783',tableId:'77783',providerUrl:'wss://sicbo-api.streamingtp.com/ws?tableId=77783&gameId=sb_77783',openRequests:[{code:216,type:'day',date:'TODAY',gameId:'sb_77783',tableId:'77783'}],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'c5-bau-cua-live',name:'Bầu Cua Live (C5)',gameId:323,adapter:'c5live',providerGameId:'bc_77784',tableId:'77784',providerUrl:'wss://baucua-api.streamingtp.com/ws?tableId=77784&gameId=bc_77784',openRequests:[{code:211,gameId:'bc_77784',tableId:'77784'},{code:216,type:'day',date:'TODAY',gameId:'bc_77784',tableId:'77784'}],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'c5-baccarat-live',name:'Baccarat Live (C5)',gameId:324,adapter:'c5live',providerGameId:'bacca_77778',tableId:'77778',providerUrl:'wss://baccarat-api.streamingtp.com/ws?tableId=77778&gameId=bacca_77778',openRequests:[{code:216,type:'day',date:'TODAY',gameId:'bacca_77778',tableId:'77778'}],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'c5-tai-xiu-jackpot',name:'Tài Xỉu Jackpot (C5)',gameId:327,adapter:'c5live',providerGameId:'sb_77782',tableId:'77782',providerUrl:'wss://api.streamingtp.com/ws?gameId=sb_77782&tableId=77782',openRequests:[],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'c5-baccarat-long-bao',name:'Baccarat Long Bảo (C5)',gameId:328,adapter:'c5live',providerGameId:'bacca_77779',tableId:'77779',providerUrl:'wss://api.streamingtp.com/ws?tableId=77779&gameId=bacca_77779',openRequests:[{code:216,type:'day',date:'TODAY',gameId:'bacca_77779',tableId:'77779'}],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'c5-xoc-dia-jackpot',name:'Xóc Đĩa Jackpot (C5)',gameId:329,adapter:'c5live',providerGameId:'xd_77785',tableId:'77785',providerUrl:'wss://xocdia-api.streamingtp.com/ws?tableId=77785&gameId=xd_77785',openRequests:[{code:211,gameId:'xd_77785',tableId:'77785'}],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'c5-roulette-live',name:'Roulette (C5)',gameId:435,adapter:'c5live',providerGameId:'lctp_roulette_77886',tableId:'77886',providerUrl:'wss://roulette-bw-api.streamingtp.com/ws?tableId=77886&gameId=lctp_roulette_77886',openRequests:[{code:211,gameId:'lctp_roulette_77886',tableId:'77886'},{code:216,type:'day',date:'TODAY',gameId:'lctp_roulette_77886',tableId:'77886'}],snapshotCommands:[100,101],resultCommands:[104],historyCommands:[]},
 {key:'sun-the-thao',name:'Sun Thể Thao',gameId:300,adapter:'sport',snapshotCommands:[],resultCommands:[]},
 {key:'volta',name:'Volta',gameId:313,adapter:'volta',snapshotCommands:[],resultCommands:[]},
 {key:'voltas',name:'VoltaS',gameId:325,adapter:'voltas',snapshotCommands:[],resultCommands:[]},
 {key:'da-ga',name:'Đá Gà',gameId:326,adapter:'cockfight',snapshotCommands:[],resultCommands:[]},
 {key:'sicbo-md5',name:'Sicbo MD5 / Tài Phú',gameId:407,adapter:'sicbo',snapshotCommands:[],resultCommands:[]}
];
export function selectGames(keys='all') { const selected=keys==='all'?games:keys.split(',').map(key=>games.find(game=>game.key===key));if(selected.some(game=>!game))throw new Error('Unknown game key. Run npm run games.');return selected; }
