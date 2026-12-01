<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Server.cat 控制台</title>
<link rel="icon" type="image/png" href="data:image/png;base64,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">
<link rel="apple-touch-icon" href="/static/apple-touch-icon.png">
<style>
:root{--bg:#0f1115;--card:#181b22;--line:#272b35;--text:#e6e8ee;--mute:#9aa1b2;--accent:#5865f2;--ok:#57d17f;--bad:#ff8a8d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,"Noto Sans TC","Microsoft JhengHei",sans-serif;line-height:1.5}
a{color:inherit;text-decoration:none}
h1{font-size:26px;margin:0 0 18px}h2{font-size:18px;margin:26px 0 12px}
input,select,textarea,button,.btn{font:inherit;color:var(--text);background:#10131a;border:1px solid var(--line);border-radius:8px;padding:9px 12px;width:100%}
textarea{min-height:100px;resize:vertical}
button,.btn{width:auto;display:inline-block;background:var(--accent);border:0;cursor:pointer;font-weight:600;color:#fff;text-align:center}
button:hover,.btn:hover{filter:brightness(1.1)}
.ghost{background:transparent;border:1px solid #3a3f4c;color:var(--text)}
.danger{background:#d83c3e}.sm{padding:6px 14px;font-size:14px}.big{padding:13px 26px;font-size:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px}
.mute{color:var(--mute)}.small{font-size:13px}.bold{font-weight:700}.grow{flex:1;min-width:0}.center{text-align:center;margin-top:20px}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:20px 48px}
.brand{display:flex;align-items:center;gap:10px;font-size:19px;font-weight:800}
.logo{width:32px;height:32px;border-radius:50%;object-fit:cover;display:inline-block;flex:none}
.who{display:flex;align-items:center;gap:10px;font-size:14px}
.wrap{max-width:1180px;margin:0 auto;padding:8px 48px 56px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px}
.sv{display:flex;align-items:center;gap:14px;padding:14px}
.row{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
.stats{display:flex;gap:28px}.stats b{display:block;font-size:26px}
.hero{display:flex;gap:56px;align-items:center;justify-content:space-between;padding:32px 48px;flex-wrap:wrap;min-height:calc(100vh - 56px)}
.sec{max-width:1100px;margin:0 auto;padding:64px 48px 8px}.sec h2{font-size:28px;margin:0 0 8px}.sec>p{margin:0 0 24px;color:var(--mute)}
.g3{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:16px}
.step{display:flex;gap:14px;align-items:flex-start}.num{width:30px;height:30px;border-radius:50%;background:var(--accent);display:grid;place-items:center;font-weight:700;flex:none}
.foot{max-width:1100px;margin:56px auto 0;padding:28px 48px 40px;border-top:1px solid var(--line);display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}
.heroL{flex:1;min-width:300px;max-width:580px}.heroL h1{font-size:60px;line-height:1.1}
.heroL p{font-size:18px;line-height:1.7;color:#aab1c2}
.eyebrow{font-size:14px;font-weight:700;color:#8f98ff;margin-bottom:14px}
.feat{width:400px;max-width:100%;display:grid;gap:16px;padding:24px}
.land{min-height:100vh;background:radial-gradient(circle at 75% 0%,#1d2140 0%,var(--bg) 55%)}
.banner{display:flex;justify-content:space-between;align-items:center;gap:24px;flex-wrap:wrap;padding:24px 28px;margin-bottom:22px;background:linear-gradient(120deg,#232a5c,var(--card))}
.bar{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}.bar input{width:300px}
.shell{display:flex;min-height:calc(100vh - 56px)}
.side{position:sticky;top:56px;height:calc(100vh - 56px);overflow:auto;width:250px;flex:none;background:#13161c;border-right:1px solid var(--line);padding:18px 14px;display:flex;flex-direction:column;gap:4px}
.gh{display:flex;align-items:center;gap:10px;padding:10px 8px 16px}.back{font-size:13px;color:var(--mute);padding:4px 8px}
.nav{padding:9px 12px;border-radius:8px;color:#aab1c2}.nav.on{background:#232838;color:#fff}
.content{flex:1;min-width:0;padding:28px 36px 56px;max-width:1000px}
.statgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px;margin-bottom:8px}
.statgrid .v{font-size:26px;font-weight:800}
.fgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.fc{display:flex;justify-content:space-between;align-items:center;gap:12px}
.pill{font-size:13px;font-weight:600;border-radius:999px;padding:4px 12px;white-space:nowrap;background:#232838;color:#aab1c2}
.pill.ok{background:#173626;color:var(--ok)}.pill.warn{background:#3a1d20;color:var(--bad)}
.form{display:grid;gap:12px}.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.field{display:grid;gap:4px;font-size:14px;color:var(--mute)}
.switch{display:flex;align-items:center;gap:8px;font-size:15px}.switch input{width:auto}
.roles{max-height:200px;overflow:auto;display:grid;gap:6px;border:1px solid var(--line);border-radius:8px;padding:8px;font-size:14px;color:var(--text)}
.roles label{display:flex;align-items:center;gap:8px}.roles input{width:auto}
#logs{margin:0;background:#0a0c10;border:1px solid var(--line);border-radius:8px;padding:12px;height:320px;overflow:auto;font:12px/1.5 ui-monospace,Consolas,monospace;white-space:pre-wrap;word-break:break-all}
#toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#000;border:1px solid var(--line);padding:10px 16px;border-radius:8px;opacity:0;transition:opacity .2s;pointer-events:none;z-index:9}
#toast.show{opacity:1}
@keyframes fadeUp{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes shimmer{to{background-position:-200% 0}}
#root>*{animation:fadeUp .35s ease both}
.fade,.pop{animation:fadeUp .3s ease both}
.heroL{animation:fadeUp .6s ease both}.feat{animation:fadeUp .6s .15s ease both}
.card,.btn,button,.nav{transition:transform .15s,border-color .15s,background .15s,filter .15s}
.sv:hover,.fgrid .card:hover,.g3 .card:hover{transform:translateY(-2px);border-color:#3a3f4c}
button:active,.btn:active{transform:scale(.97)}
.reveal{opacity:0;transform:translateY(14px);transition:opacity .5s,transform .5s}.reveal.in{opacity:1;transform:none}
.sk{height:76px;border-radius:12px;background:linear-gradient(90deg,var(--card) 25%,#20242d 50%,var(--card) 75%);background-size:200% 100%;animation:shimmer 1.2s linear infinite}
.content{position:relative}
.content.busy::after{content:"";position:absolute;left:36px;top:96px;width:28px;height:28px;border:3px solid var(--line);border-top-color:var(--accent);border-radius:50%;animation:spin .8s linear infinite}
#toast{transform:translate(-50%,12px)}#toast.show{transform:translate(-50%,0)}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
#nav{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:18px;height:56px;padding:0 24px;background:rgba(15,17,21,.88);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.nl{color:#aab1c2;font-size:15px}.nl:hover{color:#fff}
.sbox{display:flex;align-items:center;gap:8px;background:#10131a;border:1px solid var(--line);border-radius:10px;padding:0 10px;width:min(320px,40vw);color:var(--mute)}
.sbox input{border:0;background:transparent;padding:8px 0;flex:1;min-width:0}.sbox input:focus{outline:none}.sbox:focus-within{border-color:var(--accent)}
kbd{font:12px ui-monospace,Consolas,monospace;border:1px solid var(--line);border-radius:5px;padding:1px 6px;color:var(--mute)}
.nav{display:flex;align-items:center;gap:10px}.nav svg{flex:none}
.nh{font-size:12px;font-weight:600;color:var(--mute);padding:14px 12px 4px}
.ico{width:36px;height:36px;border-radius:9px;background:#232838;display:grid;place-items:center;margin-bottom:10px;color:#aab4ff}
.doc h1{margin-bottom:6px}.doc h2{font-size:20px;margin:34px 0 10px;scroll-margin-top:76px}
.doc p,.doc li{line-height:1.85;color:#c9ceda}.doc ul,.doc ol{padding-left:22px}
.doc code,.res code{background:#232838;padding:2px 6px;border-radius:5px;font:13px ui-monospace,Consolas,monospace;color:#c7ccff}
.note{border-left:3px solid var(--accent);background:#182036;border-radius:8px;padding:12px 16px;margin:12px 0;color:#c9ceda;line-height:1.7}
.doc table{width:100%;border-collapse:collapse;margin:8px 0}.doc td{padding:9px 10px;border-top:1px solid var(--line);vertical-align:top;line-height:1.6}.doc td:first-child{white-space:nowrap}
.dc{display:block}.dc:hover{border-color:var(--accent)}
.toc{width:220px;flex:none;padding:28px 16px;position:sticky;top:56px;align-self:flex-start;display:flex;flex-direction:column;gap:8px;font-size:14px}.toc a{color:var(--mute)}.toc a:hover{color:var(--text)}
mark{background:var(--accent);color:#fff;border-radius:3px;padding:0 2px}
.res{display:block;margin-bottom:12px}.res:hover{border-color:var(--accent)}
.note.warn{border-left-color:#f59e0b;background:#2a2112}.note.tip{border-left-color:#22c55e;background:#12261a}
.flow{display:flex;gap:6px;flex-wrap:wrap;margin:16px 0;align-items:stretch}
.step2{flex:1;min-width:150px;background:color-mix(in srgb,var(--c) 14%,var(--card));border:1px solid color-mix(in srgb,var(--c) 50%,transparent);border-radius:12px;padding:12px}
.sn{width:24px;height:24px;border-radius:50%;background:var(--c);color:#0f1115;font-weight:800;display:grid;place-items:center;margin-bottom:6px}
.arr{align-self:center;color:var(--mute);font-size:20px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}.chip{background:color-mix(in srgb,var(--c) 24%,var(--card));border:1px solid color-mix(in srgb,var(--c) 55%,transparent);border-radius:8px;padding:6px 12px;font-size:14px;font-weight:600}
.emb{display:flex;border-radius:8px;overflow:hidden;background:#2b2d31;max-width:540px;margin:16px 0}.emb .bar{width:4px;background:#5865f2;flex:none}
.ebody{padding:12px 14px;display:flex;gap:16px;justify-content:space-between;width:100%}
.eauth{display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;margin-bottom:8px}.eauth img{width:20px;height:20px;border-radius:50%}
.etitle{font-size:22px;font-weight:800;margin-bottom:8px}.eline{font-size:14px;color:#dbdee1;line-height:1.9}.efoot{font-size:12px;color:#949ba4;margin-top:8px}
.eav{width:72px;height:72px;border-radius:10px;flex:none;background:linear-gradient(135deg,#5865f2,#ec4899)}
.pill2{background:color-mix(in srgb,var(--c) 30%,transparent);color:#fff;border-radius:4px;padding:1px 5px;font-weight:600}
.roles2{display:flex;gap:16px;flex-wrap:wrap;margin:16px 0}.stack{flex:1;min-width:230px;display:grid;gap:8px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.role{background:color-mix(in srgb,var(--c) 22%,var(--card));border-left:4px solid var(--c);border-radius:6px;padding:8px 12px;font-size:14px}
.dhero{display:flex;gap:16px;align-items:center;padding:20px 22px;border-radius:14px;margin-bottom:6px;background:linear-gradient(120deg,color-mix(in srgb,var(--pc) 32%,var(--card)),var(--card));border:1px solid color-mix(in srgb,var(--pc) 40%,transparent)}.dhero h1{margin:0 0 2px}
.ico.big{width:52px;height:52px;margin:0;background:var(--pc);color:#0f1115;border-radius:14px;flex:none}
.doc h2{border-left:4px solid var(--pc,#5865f2);padding-left:10px}
.dc .ico{background:color-mix(in srgb,var(--c) 25%,var(--card));color:var(--c)}
.doc td.en{color:var(--mute)}.toc a:hover{color:var(--pc,#fff)}
@media(max-width:1100px){.toc{display:none}}
@media(max-width:800px){#nav{padding:0 12px;gap:10px}.nl,.sbox kbd{display:none}.side{position:static;height:auto}.top,.hero{padding-left:20px;padding-right:20px}.wrap{padding:8px 20px 40px}.shell{flex-direction:column}.side{width:100%;flex-direction:row;flex-wrap:wrap;align-items:center;border-right:0;border-bottom:1px solid var(--line)}.gh{padding:4px 8px}.content{padding:20px}.two{grid-template-columns:1fr}.heroL h1{font-size:44px}}
</style>
</head>
<body>
<header id="nav"></header>
<div id="root"></div>
<div id="toast"></div>
<script>
const $ = id => document.getElementById(id);
const root = $("root");
const mk = (tag, props = {}, ...kids) => { const el = Object.assign(document.createElement(tag), props); el.append(...kids); return el; };
const field = (label, input) => mk("label", { className: "field" }, mk("span", { textContent: label }), input);
const btn = (text, cls, fn) => mk("button", { textContent: text, className: cls || "", onclick: fn });
const pick = (items, value, empty) => {
  const s = mk("select");
  if (empty) s.add(new Option(empty, ""));
  for (const i of items) s.add(new Option(i.name, i.id));
  s.value = value || "";
  return s;
};
let info = { user: null };
let cache = null;
let timer = null;

function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 2600);
}

async function api(path, body) {
  const options = { credentials: "same-origin" };
  if (body !== undefined) {
    options.method = "POST";
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) { info.user = null; route(); }
  if (!res.ok) throw new Error(data.error || "請求失敗");
  return data;
}

function avatar(name, url, size = 44, round = false) {
  const style = `width:${size}px;height:${size}px;border-radius:${round ? "50%" : "12px"};flex:none`;
  if (url) return mk("img", { src: url, alt: "", style: style + ";object-fit:cover" });
  let h = 0;
  for (const c of name || "?") h = (h * 31 + c.charCodeAt(0)) % 360;
  return mk("div", { textContent: (name || "?").slice(0, 1).toUpperCase(), style: style + `;background:hsl(${h} 40% 35%);display:grid;place-items:center;font-weight:700` });
}
const guildIcon = g => g.icon ? `https://cdn.discordapp.com/icons/${g.id}/${g.icon}.png?size=128` : null;
const LOGO = "data:image/png;base64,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";
const brand = () => mk("a", { className: "brand", href: "#/" }, mk("img", { className: "logo", src: LOGO, alt: "" }), "Server.cat");

function fmtUp(s) {
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return d ? `${d} 天 ${h} 時` : h ? `${h} 時 ${m} 分` : `${m} 分`;
}

async function logout() {
  await api("/api/logout", {}).catch(() => {});
  info.user = null;
  cache = null;
  route();
}

function landing() {
  const steps = [["用 Discord 登入", "只讀取帳號名稱與伺服器列表"], ["選擇伺服器", "列出你能管理或能邀請機器人的伺服器"], ["開始設定", "頻道、票務、歡迎訊息、身分組一次搞定"]];
  const features = [
    ["票務系統", "分類開單、管理人員處理，關閉後可匯出對話紀錄。"],
    ["語音包廂", "加入觸發頻道就自動建立專屬語音房，房主自行管理名稱、人數與權限。"],
    ["歡迎與身分組", "自訂歡迎訊息、自動分發身分組，也能用按鈕或選單讓成員領取身分組。"],
    ["陷阱防護", "誤觸陷阱頻道的成員會被自動封鎖，並通告給管理員。"],
    ["音樂與朗讀", "貼網址播放音樂，或把文字轉成語音朗讀。"],
    ["網頁後台", "在瀏覽器裡管理所有設定，不必記指令。"],
  ];
  const faq = [
    ["登入會讀取什麼？", "只有你的 Discord 帳號名稱、頭像與伺服器列表，看不到你的訊息或私訊。"],
    ["誰能管理伺服器？", "開發者、該伺服器的擁有者，以及被授權的成員。"],
    ["邀請機器人需要什麼？", "你必須擁有該伺服器的「管理伺服器」權限。機器人只要求必要的權限，不需要管理員。"],
  ];
  const invite = info.invite ? mk("a", { className: "btn ghost big", href: info.invite, textContent: "邀請到我的伺服器" }) : "";
  const notice = info.configured ? "" : mk("p", { className: "small", style: "color:var(--bad)", textContent: "尚未設定 DISCORD_CLIENT_SECRET，請先到 Render 的環境變數設定。" });
  root.replaceChildren(mk("div", { className: "land" },
    mk("div", { className: "hero" },
      mk("div", { className: "heroL" },
        mk("div", { className: "eyebrow", textContent: "DISCORD 機器人控制台" }),
        mk("h1", { textContent: "Server.cat" }),
        mk("p", { textContent: "票務、語音包廂、歡迎訊息與安全防護，一個機器人搞定。登入後就能在網頁上管理你的伺服器。" }),
        mk("div", { className: "row" }, mk("a", { className: "btn big", href: "/login", textContent: "用 Discord 登入" }), invite),
        mk("p", { className: "mute small", textContent: "登入只會讀取你的帳號名稱與伺服器列表，看不到你的訊息或私訊。" }),
        notice),
      mk("div", { className: "card feat" }, mk("div", { className: "bold", textContent: "三個步驟開始使用" }),
        ...steps.map(([t, d], n) => mk("div", { className: "step" }, mk("span", { className: "num", textContent: n + 1 }), mk("div", {}, mk("div", { className: "bold", textContent: t }), mk("div", { className: "mute small", textContent: d })))))),
    mk("section", { className: "sec", id: "features" }, mk("h2", { textContent: "功能" }), mk("p", { textContent: "你的伺服器需要的，大多都在這裡。" }),
      mk("div", { className: "g3" }, ...features.map(([t, d], i) => mk("div", { className: "card" }, mk("div", { className: "ico" }, icon(FEAT_ICONS[i])), mk("div", { className: "bold", textContent: t }), mk("div", { className: "mute", style: "margin-top:6px", textContent: d }))))),
    mk("section", { className: "sec" }, mk("h2", { textContent: "常見問題" }),
      mk("div", { className: "g3", style: "margin-top:20px" }, ...faq.map(([q, a]) => mk("div", { className: "card" }, mk("div", { className: "bold", textContent: q }), mk("div", { className: "mute", style: "margin-top:6px", textContent: a }))))),
    mk("footer", { className: "foot" }, brand(), mk("div", { className: "row" }, mk("a", { className: "btn sm", href: "/login", textContent: "用 Discord 登入" }), info.invite ? mk("a", { className: "btn ghost sm", href: info.invite, textContent: "邀請機器人" }) : "")))); 
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { threshold: 0.15 });
  root.querySelectorAll(".sec .card").forEach((c, i) => { c.classList.add("reveal"); c.style.transitionDelay = `${(i % 3) * 80}ms`; io.observe(c); });
}

async function serversPage() {
  root.replaceChildren(mk("div", { className: "wrap" }, mk("div", { className: "cards", style: "margin-top:90px" }, ...Array.from({ length: 6 }, () => mk("div", { className: "sk" })))));
  let d;
  try { d = await api("/api/guilds"); } catch (e) { return toast(e.message); }
  cache = d;
  const state = { q: "", filter: "all", limit: 8, anim: true };
  const grid = mk("div", { className: "cards" });
  const more = mk("div", { className: "center" });
  const filters = mk("div", { className: "row" });
  const search = mk("input", { placeholder: "搜尋伺服器名稱", oninput: e => { state.q = e.target.value.toLowerCase(); state.limit = 8; draw(); } });
  search.setAttribute("aria-label", "搜尋伺服器");
  const card = g => mk("div", { className: "card sv" },
    avatar(g.name, guildIcon(g)),
    mk("div", { className: "grow" }, mk("div", { className: "bold", textContent: g.name }), mk("div", { className: "mute small", textContent: g.kind === "manage" ? `${g.members} 位成員` : "機器人尚未加入" })),
    g.kind === "manage" ? mk("a", { className: "btn sm", href: `#/g/${g.id}/overview`, textContent: "管理" }) : mk("a", { className: "btn ghost sm", href: g.url, textContent: "邀請" }));
  const draw = () => {
    const all = [...d.manage.map(g => ({ ...g, kind: "manage" })), ...d.invite.map(g => ({ ...g, kind: "invite" }))];
    const items = all.filter(g => (state.filter === "all" || state.filter === g.kind) && g.name.toLowerCase().includes(state.q));
    grid.replaceChildren(...items.slice(0, state.limit).map((g, i) => { const c = card(g); if (state.anim) { c.classList.add("pop"); c.style.animationDelay = `${i * 40}ms`; } return c; }));
    more.replaceChildren(items.length > state.limit ? btn(`顯示更多（還有 ${items.length - state.limit} 個）`, "ghost", () => { state.limit += 8; draw(); }) : "");
    filters.replaceChildren(...[["all", `全部 ${all.length}`], ["manage", `已加入 ${d.manage.length}`], ["invite", `可邀請 ${d.invite.length}`]].map(([k, t]) =>
      btn(t, "sm" + (state.filter === k ? "" : " ghost"), () => { state.filter = k; state.limit = 8; draw(); })));
  };
  draw();
  root.replaceChildren(mk("div", { className: "wrap" },
    mk("div", { className: "card banner" },
      mk("div", {}, mk("h1", { style: "margin:0 0 4px", textContent: `歡迎回來，${info.user.name}` }), mk("div", { className: "mute", textContent: "選擇一個伺服器開始管理，或邀請機器人到新的伺服器。" })),
      mk("div", { className: "stats" }, mk("div", {}, mk("b", { textContent: d.manage.length }), mk("span", { className: "mute small", textContent: "可管理" })), mk("div", {}, mk("b", { textContent: d.invite.length }), mk("span", { className: "mute small", textContent: "可邀請" })))),
    mk("div", { className: "bar" }, search, filters),
    mk("p", { className: "mute small", textContent: "只列出你有「管理伺服器」權限的伺服器可邀請；可管理的伺服器限開發者、擁有者或被授權成員。" }),
    d.invite_available ? "" : mk("p", { className: "small" }, "尚未載入可邀請的伺服器，", mk("a", { href: "/login", style: "text-decoration:underline", textContent: "重新登入" }), "即可顯示。"),
    grid, more));
  state.anim = false;
}

const PAGES = [["一般", [["overview", "總覽", "home"], ["settings", "設定", "sliders"]]], ["成員", [["welcome", "歡迎與身分組", "smile"]]], ["語音", [["voice", "語音與音樂", "music"]]]];

async function guildPage(id, page) {
  if (!cache) { try { cache = await api("/api/guilds"); } catch (e) { return; } }
  const g = cache.manage.find(x => x.id === id);
  if (!g) { location.hash = "#/"; return; }
  const groups = PAGES.concat(info.dev ? [["開發者", [["system", "日誌與系統", "terminal"]]]] : []);
  if (!groups.some(gr => gr[1].some(p => p[0] === page))) page = "overview";
  let shell = root.firstElementChild;
  if (!shell || !shell.classList.contains("shell") || shell.dataset.guild !== id) {
    const side = mk("nav", { className: "side" },
      mk("a", { className: "back", href: "#/", textContent: "← 切換伺服器" }),
      mk("div", { className: "gh" }, avatar(g.name, guildIcon(g), 38), mk("div", { className: "bold", textContent: g.name })),
      ...groups.flatMap(([title, items]) => [mk("div", { className: "nh", textContent: title }), ...items.map(([key, label, ic]) => mk("a", { className: "nav", href: `#/g/${id}/${key}` }, icon(ic), label))]));
    shell = mk("div", { className: "shell" }, side, mk("div", { className: "content" }));
    shell.dataset.guild = id;
    root.replaceChildren(shell);
  }
  for (const a of shell.querySelectorAll(".nav")) a.classList.toggle("on", a.getAttribute("href").endsWith("/" + page));
  const content = mk("div", { className: "content fade busy" });
  shell.querySelector(".content").replaceWith(content);
  try {
    await { overview, settings, welcome, voice, system }[page](id, content);
  } finally {
    content.classList.remove("busy");
  }
}

async function overview(id, box) {
  const body = mk("div");
  box.replaceChildren(mk("h1", { textContent: "總覽" }), body);
  const load = async () => {
    let d;
    try { d = await api(`/api/guilds/${id}/overview`); } catch (e) { return toast(e.message); }
    const stats = [["延遲", d.latency === null ? "-" : d.latency + " ms"], ["運行時間", fmtUp(d.uptime)], ["記憶體", d.memory + " MB"], ["成員數", d.members.toLocaleString()]];
    body.replaceChildren(
      mk("div", { className: "statgrid" }, ...stats.map(([t, v]) => mk("div", { className: "card" }, mk("div", { className: "mute small", textContent: t }), mk("div", { className: "v", textContent: v })))),
      mk("h2", { textContent: "功能狀態" }),
      mk("div", { className: "fgrid" }, ...d.features.map(f => mk("div", { className: "card fc" },
        mk("div", {}, mk("div", { className: "bold", textContent: f.label }), mk("div", { className: "mute small", textContent: f.detail })),
        mk("span", { className: "pill " + f.state, textContent: f.text })))));
  };
  await load();
  timer = setInterval(load, 10000);
}

const SETTINGS = [["room", "語音房觸發頻道", "voice"], ["trap", "陷阱頻道", "text"], ["punish", "通告頻道", "text"], ["welcome", "歡迎頻道", "text"], ["ticket_panel", "開票訊息頻道", "text"], ["ticket_pending", "待處理分類", "categories"], ["ticket_resolved", "已處理分類", "categories"]];

async function settings(id, box) {
  box.replaceChildren(mk("h1", { textContent: "設定" }));
  let d;
  try { d = await api(`/api/guilds/${id}/settings`); } catch (e) { return toast(e.message); }
  const form = mk("div", { className: "card form" });
  const autoban = mk("input", { type: "checkbox", checked: d.autoban });
  autoban.onchange = async () => {
    try { await api(`/api/guilds/${id}/autoban`, { enabled: autoban.checked }); toast("已儲存"); } catch (e) { autoban.checked = !autoban.checked; toast(e.message); }
  };
  form.append(mk("label", { className: "switch" }, autoban, "陷阱頻道自動封鎖"));
  for (const [key, label, kind] of SETTINGS) {
    const sel = pick(d[kind], d.config[key], "未設定");
    sel.onchange = async () => {
      try {
        const r = await api(`/api/guilds/${id}/settings`, { key, value: sel.value || null });
        toast(r.warning || "已儲存");
      } catch (e) { toast(e.message); settings(id, box); }
    };
    form.append(field(label, sel));
  }
  const list = mk("div", { className: "roles" });
  for (const role of d.roles) {
    const cb = mk("input", { type: "checkbox", checked: d.staff.includes(role.id) });
    cb.onchange = async () => {
      try { await api(`/api/guilds/${id}/staff`, { role_id: role.id, enabled: cb.checked }); toast("已儲存"); } catch (e) { cb.checked = !cb.checked; toast(e.message); }
    };
    list.append(mk("label", {}, cb, role.name));
  }
  form.append(field("票務管理身分組", list));
  box.append(form);
}

async function welcome(id, box) {
  box.replaceChildren(mk("h1", { textContent: "歡迎與身分組" }));
  let d;
  try { d = await api(`/api/guilds/${id}/welcome`); } catch (e) { return toast(e.message); }
  const w = d.welcome, r = d.selfrole;
  const enabled = mk("input", { type: "checkbox", checked: w.enabled });
  const channel = pick(d.text, d.channel, "未設定（不發送歡迎訊息）");
  const title = mk("input", { value: w.title, maxLength: 256 });
  const body = mk("textarea", { value: w.body, maxLength: 4000 });
  const thumb = mk("input", { value: w.thumbnail, placeholder: "%avatar% 顯示成員頭像，或填圖片網址" });
  const image = mk("input", { value: w.image, placeholder: "選填：%avatar% 顯示成員頭像，或填圖片網址" });
  const color = mk("input", { type: "color", value: w.color || "#5865f2", style: "height:40px;padding:2px" });
  const memberRole = pick(d.roles, w.member_role, "不自動給身分組");
  const botRole = pick(d.roles, w.bot_role, "不自動給身分組");
  const save = btn("儲存歡迎設定", "", async () => {
    try {
      await api(`/api/guilds/${id}/welcome`, { enabled: enabled.checked, channel: channel.value, title: title.value, body: body.value, thumbnail: thumb.value, image: image.value, color: color.value, member_role: memberRole.value, bot_role: botRole.value });
      toast("歡迎設定已儲存");
    } catch (e) { toast(e.message); }
  });
  box.append(mk("div", { className: "card form" },
    mk("div", { className: "bold", textContent: "歡迎訊息" }),
    mk("label", { className: "switch" }, enabled, "啟用歡迎訊息"),
    field("歡迎訊息頻道", channel), field("標題（顯示在最上方，旁邊附伺服器圖示）", title), field("內文（支援 Markdown）", body),
    mk("div", { className: "mute small", textContent: "變數：%user% 提及、%username% 名稱、%guild% 伺服器、%count% 人數、%avatar% 頭像網址" }),
    field("縮圖", thumb), field("大圖", image), field("訊息顏色", color),
    mk("div", { className: "two" }, field("新成員身分組", memberRole), field("機器人身分組", botRole)),
    mk("div", {}, save)));

  const srChannel = pick(d.text, r.channel, "請選擇頻道");
  const srType = pick([{ id: "button", name: "按鈕" }, { id: "select", name: "下拉選單" }], r.type);
  const srTitle = mk("input", { value: r.title, maxLength: 256 });
  const srContent = mk("textarea", { value: r.content, maxLength: 4000 });
  const list = mk("div", { className: "roles" });
  const boxes = d.roles.map(role => {
    const cb = mk("input", { type: "checkbox", value: role.id, checked: r.roles.includes(role.id) });
    list.append(mk("label", {}, cb, role.name));
    return cb;
  });
  const send = btn("發送／更新領取訊息", "", async () => {
    try {
      await api(`/api/guilds/${id}/selfrole`, { channel: srChannel.value, type: srType.value, title: srTitle.value, content: srContent.value, roles: boxes.filter(b => b.checked).map(b => b.value) });
      toast("領取訊息已發送");
    } catch (e) { toast(e.message); }
  });
  box.append(mk("h2", { textContent: "身分組領取訊息" }), mk("div", { className: "card form" },
    mk("div", { className: "mute small", textContent: "最多 15 個身分組，成員按按鈕或選單即可領取或移除。" }),
    mk("div", { className: "two" }, field("發送頻道", srChannel), field("訊息類型", srType)),
    field("標題", srTitle), field("內文（支援 Markdown）", srContent), field("身分組清單", list), mk("div", {}, send)));
}

async function voice(id, box) {
  box.replaceChildren(mk("h1", { textContent: "語音與音樂" }));
  let o, c;
  try { [o, c] = await Promise.all([api(`/api/guilds/${id}/overview`), api(`/api/guilds/${id}/channels`)]); } catch (e) { return toast(e.message); }
  const status = mk("div", { className: "card fc" },
    mk("div", {}, mk("div", { className: "bold", textContent: o.voice ? `目前在語音頻道：${o.voice}` : "機器人目前不在語音頻道" }), mk("div", { className: "mute small", textContent: o.playing ? `播放中：${o.playing}` : "目前沒有播放" })),
    o.voice ? btn("停止並離開", "ghost", async () => {
      try { await api(`/api/guilds/${id}/voice/leave`, {}); toast("已離開語音頻道"); voice(id, box); } catch (e) { toast(e.message); }
    }) : "");
  const ch = pick(c.channels, "", "");
  const text = mk("textarea", { maxLength: 2000, placeholder: "輸入要發送的訊息（不會觸發 @ 提及）" });
  const send = btn("發送", "", async () => {
    if (!text.value.trim() || !ch.value) return toast("請選擇頻道並輸入訊息");
    try { await api("/api/send", { channel_id: ch.value, content: text.value }); text.value = ""; toast("已發送"); } catch (e) { toast(e.message); }
  });
  box.append(status, mk("h2", { textContent: "以機器人身分發送訊息" }), mk("div", { className: "card form" }, field("頻道", ch), text, mk("div", {}, send)));
}

async function system(id, box) {
  const logs = mk("pre", { id: "logs" });
  box.replaceChildren(mk("h1", { textContent: "日誌與系統" }),
    mk("div", { className: "card fc" }, mk("div", {}, mk("div", { className: "bold", textContent: "重新啟動機器人" }), mk("div", { className: "mute small", textContent: "約需 30 到 90 秒，期間所有指令都無法使用。" })),
      btn("重新啟動", "danger", async () => {
        if (!confirm("確定要重新啟動機器人嗎？")) return;
        try { await api("/api/restart", {}); toast("正在重新啟動，請稍候再重新整理"); } catch (e) { toast(e.message); }
      })),
    mk("h2", { textContent: "機器人日誌" }), logs);
  const load = async () => {
    try {
      const d = await api("/api/logs");
      const stick = logs.scrollTop + logs.clientHeight >= logs.scrollHeight - 30;
      logs.textContent = d.lines.join("\n");
      if (stick) logs.scrollTop = logs.scrollHeight;
    } catch (e) {}
  };
  await load();
  logs.scrollTop = logs.scrollHeight;
  timer = setInterval(load, 10000);
}

const FEAT_ICONS = ["ticket", "mic", "smile", "shield", "music", "sliders"];
const ICONS = {
  home: '<path d="M3 9.5 12 3l9 6.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',
  sliders: '<path d="M21 4h-7M10 4H3M21 12h-9M8 12H3M21 20h-5M12 20H3M14 2v4M8 10v4M16 18v4"/>',
  smile: '<circle cx="12" cy="12" r="10"/><path d="M8 14s1.5 2 4 2 4-2 4-2M9 9h.01M15 9h.01"/>',
  tag: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L2 12V2h10l8.6 8.6a2 2 0 0 1 0 2.8zM7 7h.01"/>',
  ticket: '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2zM13 5v2M13 17v2M13 11v2"/>',
  mic: '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3zM19 10v2a7 7 0 0 1-14 0v-2M12 19v3"/>',
  music: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  terminal: '<path d="m4 17 6-6-6-6M12 19h8"/>',
  help: '<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01"/>',
  rocket: '<path d="M4.5 16.5c-1.5 1.3-2 5-2 5s3.7-.5 5-2c.7-.8.7-2.1-.1-2.9a2.2 2.2 0 0 0-2.9-.1zM12 15l-3-3a22 22 0 0 1 2-3.9A12.9 12.9 0 0 1 22 2c0 2.7-.8 7.5-6 11a22 22 0 0 1-4 2z"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  layout: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 21V9"/>',
};
function icon(name, size = 18) {
  const span = document.createElement("span");
  span.style.display = "inline-flex";
  span.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
  return span;
}

const DOCS = [
  ["開始使用", [
    ["start", "快速入門", "rocket", [
      ["這是什麼", "Server.cat 是一隻 Discord 管理機器人，提供票務、語音包廂、歡迎訊息、身分組領取、陷阱防護、音樂與朗讀，並附網頁後台，讓你在瀏覽器裡管理設定。",
        ["cards", [["welcome", "自訂歡迎訊息與自動給身分組"], ["selfroles", "按鈕或選單領取身分組"], ["voice", "加入即建立專屬語音房"], ["tickets", "分類開單與管理"], ["security", "陷阱頻道與處罰指令"], ["music", "播放音樂與文字轉語音"]]]],
      ["邀請機器人", "在首頁或導覽列按「邀請機器人」，選擇伺服器並授權。你必須擁有該伺服器的「管理伺服器」權限。機器人只要求必要的權限，不需要管理員。",
        ["roles"], ["warn", "機器人的身分組位置要放在你想讓它管理的身分組上方，否則自動給身分組與領取身分組會失敗。"]],
      ["登入後台", "按「用 Discord 登入」。登入只會讀取你的帳號名稱、頭像與伺服器列表，看不到訊息或私訊。",
        ["ul", ["可管理的伺服器：開發者、伺服器擁有者，以及被 `/set op_access` 授權的成員。", "機器人還沒加入、但你有權限邀請的伺服器，會顯示「邀請」按鈕。"]]],
      ["第一次設定", "建議依序完成下面四項，都可以在後台「設定」頁完成，也可以用 `/set` 指令。",
        ["ol", ["歡迎頻道與歡迎訊息", "語音房觸發頻道", "票務：開票訊息頻道、待處理分類、已處理分類、管理身分組", "陷阱頻道與通告頻道"]]],
    ]],
    ["dashboard", "使用後台", "layout", [
      ["選擇伺服器", "登入後會列出你可以管理與可以邀請的伺服器，可以搜尋名稱、依「全部 / 已加入 / 可邀請」篩選，數量多時按「顯示更多」。", ["flow", [["#5865f2", "登入", "用 Discord"], ["#3b82f6", "選擇伺服器", "可管理的"], ["#22c55e", "總覽 / 設定", "頻道與分類"], ["#ec4899", "歡迎與身分組", "訊息與領取"]]]],
      ["總覽", "顯示機器人的延遲、運行時間、記憶體與成員數，以及陷阱、語音包廂、票務、歡迎訊息四項功能目前是否運作。"],
      ["設定", "設定語音房觸發頻道、陷阱頻道、通告頻道、歡迎頻道、開票訊息頻道、待處理與已處理分類、票務管理身分組，並可開關陷阱頻道自動封鎖。選擇後立即儲存。"],
      ["歡迎與身分組", "編輯歡迎訊息與自動分發的身分組，以及發送身分組領取訊息。詳見「歡迎訊息」與「身分組領取」。"],
      ["語音與音樂", "查看機器人目前所在的語音頻道與播放的歌曲，可以「停止並離開」，也可以選頻道以機器人的身分發送訊息（不會觸發 @ 提及）。"],
      ["日誌與系統", "只有開發者看得到：重新啟動機器人，以及查看最近的機器人日誌。"],
    ]],
  ]],
  ["功能教學", [
    ["welcome", "歡迎訊息", "smile", [
      ["啟用歡迎訊息", "用 `/set channel type:welcome` 選擇歡迎頻道，或到後台「歡迎與身分組」選擇。設定好就會用預設訊息歡迎新成員。機器人加入不會發送歡迎訊息。"],
      ["訊息內容", "標題會顯示在訊息最上方，旁邊附伺服器圖示，只能是純文字。內文支援 Markdown。你也可以設定縮圖、大圖與訊息顏色。訊息底部會顯示時間。",
        ["embed"], ["tip", "縮圖和大圖都可以填 `%avatar%`，會顯示新成員的頭像，或填 `http` 開頭的圖片網址。"]],
      ["可用變數", "標題與內文都可以使用：",
        ["table", [["%user%", "提及新成員"], ["%username%", "新成員的顯示名稱"], ["%guild%", "伺服器名稱"], ["%count%", "目前成員數"], ["%avatar%", "新成員的頭像網址"]]]],
      ["提及頻道", "在內文寫 `<#頻道ID>` 就會顯示成可點擊的頻道。對頻道按右鍵複製 ID 即可。"],
      ["自動分發身分組", "後台可以分別設定「新成員身分組」與「機器人身分組」，加入時自動給予，即使沒有設定歡迎頻道也會給。機器人需要「管理身分組」權限，且該身分組的位置要在機器人的身分組下方。"],
    ]],
    ["selfroles", "身分組領取", "tag", [
      ["建立領取訊息", "到後台「歡迎與身分組」下半部：選擇發送頻道、訊息類型（按鈕或下拉選單）、標題、內文（支援 Markdown），勾選最多 15 個身分組，按「發送／更新領取訊息」。"],
      ["成員怎麼使用", "按鈕：按一下取得，再按一次移除。下拉選單：選到的給予，沒選到的移除。結果只有本人看得到。", ["chips", [["#5865f2", "旅行者"], ["#22c55e", "遊戲玩家"], ["#ec4899", "活動通知"], ["#f59e0b", "下拉選單 ▾"]]]],
      ["更新與重啟", "再次發送會更新同一則訊息，不會重複發。機器人重啟後按鈕仍然有效。"],
    ]],
    ["voice", "語音包廂", "mic", [
      ["設定觸發頻道", "用 `/set channel type:room` 選擇一個語音頻道當觸發頻道，它必須是語音頻道，並且位於某個分類之下。成員加入後會自動建立「名稱的語音頻道」並被移進去，成為房主，頻道的文字聊天區會出現控制面板。", ["flow", [["#22c55e", "加入觸發頻道", "點進去就好"], ["#3b82f6", "自動建立專屬房", "名稱的語音頻道"], ["#a855f7", "成為房主", "出現控制面板"], ["#ef4444", "全員離開", "自動刪除"]]]],
      ["頻道設定", "面板上方的選單：",
        ["ul", ["修改名稱、人數限制、頻道狀態", "遊戲主題：把頻道名稱改成你正在玩的遊戲", "組隊尋人：發出尋找隊友的訊息", "調整音質（位元率）、查看語音區域", "專屬文字房：建立只給房內成員的文字頻道", "年齡分級：切換 NSFW", "聲明房主：原房主不在頻道時接管"]]],
      ["頻道權限", "面板下方的選單：",
        ["ul", ["上鎖與解鎖頻道、隱藏與取消隱藏", "允許成員、踢出與封鎖成員、邀請成員", "讓渡房主"]]],
      ["自動清理", "所有人離開後，語音包廂會自動刪除，專屬文字房也會一併刪除。"],
    ]],
    ["tickets", "票務系統", "ticket", [
      ["設定票務", "用 `/set ticket` 依序設定，或到後台「設定」頁：開票訊息頻道（設定後會立即發送開票面板）、待處理分類、已處理分類，以及票務管理身分組。用 `info` 可以檢視目前設定。",
        ["warn", "待處理與已處理分類沒設定時，成員無法開票。機器人需要在分類裡有「管理頻道」權限。"]],
      ["開票流程", "成員在開票面板選擇類別（申訴檢舉、問題詢問、意見回報），填寫表單後會建立只有本人與管理人員看得到的私人頻道。每個類別每人最多一張。", ["flow", [["#f59e0b", "選擇類別", "開票面板的選單"], ["#3b82f6", "填寫表單", "說明事由"], ["#22c55e", "建立私人頻道", "放進待處理分類"], ["#a855f7", "管理人員處理", "回覆並解決"]]]],
      ["處理與關閉", "開單者或管理人員按「關閉工單」，頻道會移到已處理分類，接著可以選擇：復原工單與刪除頻道（僅管理人員）、匯出對話檔案（開單者或管理人員）。管理人員是票務管理身分組、有「管理頻道」權限的人與開發者。", ["flow", [["#f59e0b", "關閉工單", "移到已處理分類"], ["#22c55e", "復原工單", "回到待處理（管理人員）"], ["#ef4444", "刪除頻道", "5 秒後刪除（管理人員）"], ["#3b82f6", "匯出對話", "產生文字檔"]]]],
      ["前綴指令", "也可以在聊天室使用：",
        ["table", [["!new", "開啟一張工單"], ["!user @成員", "邀請成員加入目前的工單（管理人員）"], ["!close", "開啟工單管理選項（開單者或管理人員）"]]]],
    ]],
    ["security", "陷阱與處罰", "shield", [
      ["設定陷阱頻道", "用 `/set channel type:trap` 選擇陷阱頻道、`type:punish` 選擇通告頻道，再用 `/set autoban status:on` 開啟自動封鎖。"],
      ["運作方式", "有人在陷阱頻道發言時，機器人會刪除訊息、封鎖該成員，並在通告頻道發出通告。開發者、伺服器擁有者與白名單成員不受影響。用 `/set whitelist` 新增或移除白名單。", ["flow", [["#f59e0b", "有人在陷阱頻道發言", "沒有白名單"], ["#ef4444", "刪除訊息", ""], ["#a855f7", "封鎖成員", ""], ["#3b82f6", "通告", "發到通告頻道"]]]],
      ["處罰指令", "`/punish` 可以封鎖、踢出或禁言成員。可填原因、禁言分鐘數，以及 `announce` 決定要不要發通告到通告頻道，預設會發送。"],
    ]],
    ["music", "音樂與朗讀", "music", [
      ["播放音樂", "先加入語音頻道，用 `/music action:play` 貼上網址。支援 Bilibili 與 yt-dlp 支援的網站。`/music action:join` 與 `leave` 可讓機器人加入或離開，`/stop` 停止播放。"],
      ["播放面板", "播放時會發出面板：暫停與繼續、重複（預設開啟）、音量加減、更新進度、停止播放、退出頻道。你必須和機器人在同一個語音頻道才能操作。", ["chips", [["#5865f2", "⏯ 暫停/繼續"], ["#22c55e", "🔁 重複"], ["#64748b", "🔊 音量 +"], ["#64748b", "🔉 音量 -"], ["#64748b", "🔄 更新進度"], ["#ef4444", "⏹ 停止播放"], ["#ef4444", "🚪 退出頻道"]]]],
      ["文字轉語音", "`/tts` 輸入最多 300 字，可選國語、粵語、簡中、日語、英語，機器人會在你的語音頻道朗讀，並中斷目前播放的音樂。"],
    ]],
  ]],
  ["參考", [
    ["commands", "指令一覽", "terminal", [
      ["權限 Permissions", "斜線指令需要開發者、伺服器擁有者或被授權成員才能使用，`/restart` 只有開發者可用。Slash commands need a developer, the server owner or an authorized member; `/restart` is developers only.",
        ["tip", "Discord 客戶端語言是英文時，指令說明顯示英文，其他語言顯示中文。English clients see English command descriptions; everyone else sees Chinese."]],
      ["設定 Settings", "", ["table", [["/set channel", "設定通告、陷阱、語音房、歡迎頻道", "Set the announcement, trap, voice room or welcome channel"], ["/set ticket", "設定票務頻道、分類與管理身分組", "Set ticket panel, categories and staff roles"], ["/set whitelist", "管理免疫陷阱與處罰的白名單", "Manage the trap and punishment whitelist"], ["/set autoban", "開關陷阱頻道自動封鎖", "Turn trap auto-ban on or off"], ["/set op_access", "授權或剝奪臨時操作權限", "Grant or revoke temporary operator access"]]]],
      ["管理 Moderation", "", ["table", [["/punish", "封鎖、踢出或禁言，可選擇是否發通告", "Ban, kick or time out, with optional announcement"], ["/role", "給予、移除身分組，或給予與清除成員的頻道權限", "Add or remove roles, or grant and clear channel permissions"], ["/del_msg", "批次清理訊息，可依成員、關鍵字、時間篩選", "Bulk delete by member, keyword or time"], ["/server_mute", "全服文字與語音鎖定或解鎖", "Lock or unlock chat and speaking server-wide"], ["/move_all", "把所有語音成員移到指定頻道", "Move everyone in voice to one channel"], ["/backup", "匯出或還原伺服器結構", "Export or restore the server structure"]]]],
      ["音樂與語音 Music and voice", "", ["table", [["/music", "加入、離開語音頻道或播放網址音樂", "Join, leave or play music from a URL"], ["/stop", "停止目前播放", "Stop playback"], ["/tts", "文字轉語音朗讀", "Text-to-speech"]]]],
      ["資訊與私訊 Info and DMs", "", ["table", [["/help", "顯示指令手冊", "Show the command manual"], ["/test", "查看機器人延遲與效能", "Show bot latency and performance"], ["/whois", "查看成員的詳細資料", "Show member details"], ["/dm", "以機器人名義私訊成員", "DM a member as the bot"], ["/get_dm", "調閱機器人與該成員的私訊紀錄", "View the bot's DM history with a member"]]]],
      ["開發者專用 Developers only", "", ["table", [["/restart", "重新啟動機器人", "Restart the bot"], ["/backdoor", "取得永久邀請連結", "Get a permanent invite link"], ["/bye", "讓機器人退出目前的伺服器", "Make the bot leave this server"]]]],
    ]],
    ["faq", "常見問題", "help", [
      ["登入顯示 Invalid redirect_uri", "表示 Discord 開發者後台沒有登記正確的轉址。到 OAuth2 的 Redirects 新增 `網站網址/callback` 並儲存，網址要逐字一致。"],
      ["新指令沒有出現", "Discord 會快取指令清單，電腦版按 `Ctrl+R`，手機版完全關閉 App 再開。"],
      ["身分組沒有自動給", "確認機器人有「管理身分組」權限，而且它的身分組位置在要給的身分組上方。"],
      ["重啟後設定還在嗎", "在。設定會存進指定的資料頻道，重啟後自動讀回。"],
      ["為什麼進不了某個伺服器的管理頁", "只有開發者、該伺服器擁有者與被授權的成員可以管理。請擁有者用 `/set op_access` 授權你。"],
      ["音樂播放失敗", "可能是來源網站限制了機器人所在的主機，換一個來源再試，例如 Bilibili。"],
    ]],
  ]],
];

const PAGE_COLOR = { start: "#5865f2", dashboard: "#3b82f6", welcome: "#ec4899", selfroles: "#a855f7", voice: "#22c55e", tickets: "#f59e0b", security: "#ef4444", music: "#06b6d4", commands: "#8b5cf6", faq: "#14b8a6" };
const PAGE_DESC = { start: "從邀請到第一次設定，五分鐘上手。", dashboard: "在瀏覽器裡管理你的伺服器。", welcome: "自訂歡迎訊息，並自動分發身分組。", selfroles: "讓成員自己用按鈕或選單領取身分組。", voice: "加入就建立專屬語音房，房主自行管理。", tickets: "分類開單、處理與關閉。", security: "陷阱頻道自動防護，以及處罰指令。", music: "播放音樂與朗讀文字。", commands: "所有指令一覽，中英對照 / Bilingual command list.", faq: "遇到問題先看這裡。" };
const colored = p => { const i = icon(p.icon); i.style.color = PAGE_COLOR[p.slug]; return i; };
const ALL = DOCS.flatMap(([group, pages]) => pages.map(([slug, title, ic, sections]) => ({ slug, title, icon: ic, sections })));
const inline = s => s.split("`").map((t, i) => (i % 2 ? mk("code", { textContent: t }) : document.createTextNode(t)));
const blockText = b => {
  if (typeof b === "string") return b;
  const [t, v] = b;
  if (t === "ul" || t === "ol") return v.join(" ");
  if (t === "note" || t === "warn" || t === "tip") return v;
  if (t === "cards") return v.map(x => x[1]).join(" ");
  if (t === "flow") return v.map(s => s[1] + " " + s[2]).join(" ");
  if (t === "chips") return v.map(c => c[1]).join(" ");
  if (t === "table") return v.map(r => r.join(" ")).join(" ");
  return "";
};
const INDEX = ALL.flatMap(p => p.sections.map((s, i) => ({ slug: p.slug, page: p.title, id: "s" + i, title: s[0], text: s.slice(1).map(blockText).join(" ") })));

function embedMock() {
  const pill = (t, c) => mk("span", { className: "pill2", style: `--c:${c}`, textContent: t });
  return mk("div", { className: "emb" }, mk("div", { className: "bar" }), mk("div", { className: "ebody" },
    mk("div", {},
      mk("div", { className: "eauth" }, mk("img", { src: LOGO, alt: "" }), "旅行者 Server.cat 歡迎你！"),
      mk("div", { className: "etitle" }, "嗨！", pill("@新成員", "#5865f2")),
      mk("div", { className: "eline" }, "歡迎來到 ", mk("b", { textContent: "Server.cat" }), "，你是第 ", mk("b", { textContent: "128" }), " 位成員"),
      mk("div", { className: "eline" }, pill("# 公告", "#f59e0b"), " 取得最新資訊"),
      mk("div", { className: "eline" }, pill("# 聊天", "#22c55e"), " 與我們聊天"),
      mk("div", { className: "efoot", textContent: "今天 18:04" })),
    mk("div", { className: "eav" })));
}

function rolesMock() {
  const stack = (title, ok, rows) => mk("div", { className: "stack" }, mk("div", { className: "bold", style: `color:${ok ? "#57d17f" : "#ff8a8d"}`, textContent: title }),
    ...rows.map(([c, t]) => mk("div", { className: "role", style: `--c:${c}`, textContent: t })));
  return mk("div", { className: "roles2" },
    stack("✓ 正確：機器人在上面", true, [["#ef4444", "管理員"], ["#5865f2", "Server.cat（機器人）"], ["#22c55e", "旅行者"], ["#14b8a6", "新成員"]]),
    stack("✗ 錯誤：機器人在下面", false, [["#ef4444", "管理員"], ["#22c55e", "旅行者"], ["#5865f2", "Server.cat（機器人）"], ["#14b8a6", "新成員"]]));
}

function block(b) {
  if (typeof b === "string") return b ? mk("p", {}, ...inline(b)) : "";
  const [t, v] = b;
  if (t === "ul" || t === "ol") return mk(t, {}, ...v.map(x => mk("li", {}, ...inline(x))));
  if (t === "note" || t === "warn" || t === "tip") return mk("div", { className: "note " + t }, ...inline(v));
  if (t === "flow") return mk("div", { className: "flow" }, ...v.flatMap(([c, title, sub], i) => [i ? mk("div", { className: "arr", textContent: "→" }) : "", mk("div", { className: "step2", style: `--c:${c}` }, mk("div", { className: "sn", textContent: i + 1 }), mk("div", { className: "bold", textContent: title }), mk("div", { className: "mute small", textContent: sub }))]));
  if (t === "chips") return mk("div", { className: "chips" }, ...v.map(([c, text]) => mk("span", { className: "chip", style: `--c:${c}`, textContent: text })));
  if (t === "embed") return embedMock();
  if (t === "roles") return rolesMock();
  if (t === "table") return mk("table", {}, mk("tbody", {}, ...v.map(([a, c, e]) => mk("tr", {}, mk("td", {}, mk("code", { textContent: a })), mk("td", { textContent: c }), ...(e ? [mk("td", { className: "en", textContent: e })] : [])))));
  return mk("div", { className: "g3" }, ...v.map(([slug, desc]) => {
    const p = ALL.find(x => x.slug === slug);
    return mk("a", { className: "card dc", href: `#/docs/${slug}`, style: `--c:${PAGE_COLOR[slug]}` }, mk("div", { className: "ico" }, icon(p.icon)), mk("div", { className: "bold", textContent: p.title }), mk("div", { className: "mute small", textContent: desc }));
  }));
}

function docsPage(hash) {
  const m = hash.match(/^#\/docs\/?([\w-]*)\/?([\w-]*)/);
  const page = ALL.find(p => p.slug === (m && m[1])) || ALL[0];
  const side = mk("nav", { className: "side" }, ...DOCS.flatMap(([group, pages]) => [mk("div", { className: "nh", textContent: group }),
    ...pages.map(p => mk("a", { className: "nav" + (p.slug === page.slug ? " on" : ""), href: `#/docs/${p.slug}` }, colored(p), p.title))]));
  const article = mk("article", { className: "doc", style: `--pc:${PAGE_COLOR[page.slug]}` }, mk("div", { className: "dhero" }, mk("div", { className: "ico big" }, icon(page.icon, 26)), mk("div", {}, mk("h1", { textContent: page.title }), mk("div", { className: "mute", textContent: PAGE_DESC[page.slug] }))),
    ...page.sections.flatMap((s, i) => [mk("h2", { id: "sec-s" + i, textContent: s[0] }), ...s.slice(1).map(block)]));
  const toc = mk("aside", { className: "toc" }, mk("div", { className: "nh", style: "padding:0", textContent: "本頁目錄" }),
    ...page.sections.map((s, i) => mk("a", { href: `#/docs/${page.slug}/s${i}`, textContent: s[0] })));
  root.replaceChildren(mk("div", { className: "shell" }, side, mk("div", { className: "content" }, article), toc));
  const target = m && m[2] ? document.getElementById("sec-" + m[2]) : null;
  if (target) target.scrollIntoView(); else window.scrollTo(0, 0);
}

function snippet(text, terms) {
  const low = text.toLowerCase();
  const at = Math.max(0, Math.min(...terms.map(w => low.indexOf(w)).filter(i => i >= 0), text.length) - 30);
  const part = (at ? "…" : "") + text.slice(at, at + 110) + (at + 110 < text.length ? "…" : "");
  const re = new RegExp("(" + terms.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")", "gi");
  return part.split(re).map((t, i) => (i % 2 ? mk("mark", { textContent: t }) : document.createTextNode(t)));
}

function searchPage(hash) {
  let q = "";
  try { q = decodeURIComponent(hash.replace(/^#\/search\/?/, "")); } catch (e) {}
  const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
  const results = terms.length ? INDEX.map(e => {
    const t = (e.page + " " + e.title).toLowerCase(), b = e.text.toLowerCase();
    if (!terms.every(w => t.includes(w) || b.includes(w))) return null;
    return { e, score: terms.reduce((n, w) => n + (t.includes(w) ? 3 : 0) + (b.includes(w) ? 1 : 0), 0) };
  }).filter(Boolean).sort((a, b) => b.score - a.score) : [];
  const list = results.length ? results.map(({ e }) => mk("a", { className: "card res", href: `#/docs/${e.slug}/${e.id}` },
    mk("div", { className: "bold", textContent: `${e.page} › ${e.title}` }), mk("div", { className: "mute small", style: "margin-top:4px" }, ...snippet(e.title + "：" + e.text, terms))))
    : [mk("div", { className: "card mute", textContent: terms.length ? `找不到「${q}」的結果，試試其他關鍵字。` : "請在上方輸入關鍵字搜尋。" }),
      mk("p", {}, mk("a", { href: "#/docs/start", style: "text-decoration:underline", textContent: "前往使用教學" }))];
  root.replaceChildren(mk("div", { className: "wrap doc" }, mk("h1", { textContent: "搜尋結果" }), mk("p", { className: "mute", textContent: terms.length ? `「${q}」共 ${results.length} 筆結果` : "" }), ...list));
  window.scrollTo(0, 0);
}

function renderNav() {
  const u = info.user;
  let q = "";
  try { q = decodeURIComponent((location.hash.match(/^#\/search\/(.*)/) || [])[1] || ""); } catch (e) {}
  const input = mk("input", { id: "q", placeholder: "搜尋教學與指令", value: q });
  input.setAttribute("aria-label", "全站搜尋");
  input.onkeydown = e => {
    if (e.key === "Enter" && input.value.trim()) { location.hash = "#/search/" + encodeURIComponent(input.value.trim()); input.blur(); }
    else if (e.key === "Escape") input.blur();
  };
  const url = u && u.avatar ? `https://cdn.discordapp.com/avatars/${u.id}/${u.avatar}.png?size=64` : null;
  const right = u ? [avatar(u.name, url, 30, true), u.name, btn("登出", "ghost sm", logout)]
    : [info.invite ? mk("a", { className: "btn ghost sm", href: info.invite, textContent: "邀請機器人" }) : "", mk("a", { className: "btn sm", href: "/login", textContent: "登入" })];
  $("nav").replaceChildren(brand(), mk("a", { className: "nl", href: "#/docs/start", textContent: "使用教學" }), mk("a", { className: "nl", href: "#/", textContent: "控制台" }),
    mk("div", { className: "grow" }), mk("div", { className: "sbox" }, icon("search", 16), input, mk("kbd", { textContent: "Ctrl K" })), mk("div", { className: "who" }, ...right));
}
document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); const q = $("q"); if (q) { q.focus(); q.select(); } }
});

function route() {
  clearInterval(timer);
  renderNav();
  if (location.hash.startsWith("#/docs")) return docsPage(location.hash);
  if (location.hash.startsWith("#/search")) return searchPage(location.hash);
  window.scrollTo(0, 0);
  if (!info.user) return landing();
  const m = location.hash.match(/^#\/g\/(\d+)\/(\w+)/);
  if (m) return guildPage(m[1], m[2]);
  serversPage();
}

window.onhashchange = route;
(async () => {
  try { info = await (await fetch("/api/me", { credentials: "same-origin" })).json(); } catch (e) {}
  if (location.hash.includes("error=login")) toast("Discord 登入失敗，請再試一次");
  route();
})();
</script>
</body>
</html>
