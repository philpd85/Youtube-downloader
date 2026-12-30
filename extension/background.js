// Holds the connection to the desktop app, so a download carries on when the popup closes.
const HOST = "local.youtube_downloader";
const IDLE_MS = 3 * 60 * 1000;

let native = null;
let popup = null;
let idle = null;
let next = null;            // link asked for while another lookup was running
const S = {
  busy: null,               // null, "fetch", "download" or "folder"
  url: "", video: null, choice: 0, audio: false, folder: "",
  message: "", error: false, bar: 0, saved: false, cancelling: false, missing: false,
};
const ready = chrome.storage.local.get(["audio", "folder"]).then((v) => Object.assign(S, v));

const size = (n) => n >= 1e9 ? (n / 1e9).toFixed(2) + " GB" : Math.max(n / 1e6, 0.1).toFixed(1) + " MB";
function time(s) {
  s = Math.floor(s);
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, p = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${p(m)}:${p(s % 60)}` : `${m}:${p(s % 60)}`;
}

function show(change = {}) {
  Object.assign(S, change);
  popup?.postMessage(S);
}

function badge(text, color = "#0B7A5C") {
  chrome.action.setBadgeBackgroundColor({ color });
  chrome.action.setBadgeText({ text });
}

function connect() {
  if (native) return;
  native = chrome.runtime.connectNative(HOST);
  native.onMessage.addListener(onNative);
  native.onDisconnect.addListener(() => {
    const why = chrome.runtime.lastError?.message || "";
    native = null;
    const missing = /not found|forbidden/i.test(why);
    if (S.busy) badge("");
    if (S.busy || missing) {
      show({
        busy: null, bar: 0, error: true, missing, cancelling: false, video: null,
        message: missing ? "" : "The YouTube Downloader app stopped. Try again.",
      });
    }
  });
  native.postMessage({ cmd: "hello" });
}

function rest() {
  clearTimeout(idle);
  if (!popup && !S.busy) {
    idle = setTimeout(() => {
      native?.disconnect();
      native = null;
      S.video = null;
    }, IDLE_MS);
  }
}

function hint() {
  const list = S.video.choices, c = list[S.choice];
  const best = Math.max(...list.map((x) => x.height));
  let message = "";
  if (c.height > 1080) message = "Above Full HD, some older players and TVs can't play the file. VLC can.";
  else if (c.height && best < 1080) message = `The best quality available for this video is ${best}p.`;
  show({ message, error: false });
}

function pickDefault() {
  const list = S.video.choices;
  if (list.every((c) => c.audio)) S.audio = true;
  // start on Full HD; anything higher is there for the picking
  let i = list.findIndex((c) => c.audio === S.audio && c.height <= 1080);
  if (i < 0) i = list.findIndex((c) => c.audio === S.audio);
  S.choice = i;
  hint();
}

function fetchVideo(url) {
  if (S.busy === "fetch") {
    next = url;
    return;
  }
  if (S.busy) return;
  badge("");
  show({ busy: "fetch", url, video: null, message: "Looking up the video…", error: false,
         bar: null, saved: false, missing: false });
  connect();
  native.postMessage({ cmd: "fetch", url });
}

function onNative(m) {
  if (m.type === "hello") {
    if (!S.folder) show({ folder: m.folder });
    return;
  }
  if (m.type === "progress") {
    if (S.cancelling) return;
    if (m.fraction === null) {
      badge("…");
      return show({ bar: null, message: m.stage + "…" });
    }
    const pct = Math.round(m.fraction * 100) + "%";
    badge(pct);
    const bits = [`${m.stage}  ${pct}`];
    if (m.speed) bits.push(size(m.speed) + "/s");
    if (m.eta) bits.push(time(m.eta) + " left");
    return show({ bar: m.fraction, message: bits.join("  ·  ") });
  }

  // everything below ends a job
  const was = S.busy;
  S.busy = null;
  S.cancelling = false;
  if (was === "fetch" && next && next !== S.url) {
    const url = next;
    next = null;
    return fetchVideo(url);
  }
  next = null;
  if (m.type === "video") {
    S.video = m;
    S.bar = 0;
    pickDefault();
  } else if (m.type === "saved") {
    badge("✓");
    show({ bar: 1, saved: true, message: "Saved " + m.name, error: false });
  } else if (m.type === "folder") {
    chrome.storage.local.set({ folder: m.path });
    show({ folder: m.path });
  } else if (m.type === "cancelled") {
    badge("");
    show({ bar: 0, message: "Cancelled. Download again to pick up where it stopped.", error: false });
  } else if (m.type === "error") {
    badge(was === "download" ? "!" : "", "#B3261E");
    show({ bar: 0, message: m.message, error: true });
  }
  rest();
}

const actions = {
  open({ url }) {
    if (S.saved || S.error) badge("");
    if (S.error && !S.busy) Object.assign(S, { error: false, message: "" });
    if (url && !S.busy && (url !== S.url || !S.video)) fetchVideo(url);
    else if (url && S.busy === "fetch" && url !== S.url) next = url;
    else if (!S.busy && !native) connect();     // fills in the folder, or finds the app missing
    show();
  },
  fetch({ url }) { fetchVideo(url); },
  audio({ on }) {
    if (S.busy) return;
    S.audio = on;
    chrome.storage.local.set({ audio: on });
    pickDefault();
  },
  choice({ index }) {
    if (S.busy) return;
    S.choice = index;
    hint();
  },
  download() {
    if (S.busy || !S.video || !native) return;
    show({ busy: "download", bar: 0, message: "Starting…", error: false, saved: false });
    native.postMessage({ cmd: "download", choice: S.choice, folder: S.folder });
  },
  cancel() {
    show({ cancelling: true, message: "Cancelling…" });
    native?.postMessage({ cmd: "cancel" });
  },
  folder() {
    if (S.busy) return;
    connect();
    show({ busy: "folder" });
    native.postMessage({ cmd: "pick_folder", folder: S.folder });
  },
  reveal() { native?.postMessage({ cmd: "open_folder" }); },
};

chrome.runtime.onConnect.addListener((port) => {
  popup = port;
  clearTimeout(idle);
  port.onMessage.addListener(async (m) => {
    await ready;
    actions[m.do]?.(m);
  });
  port.onDisconnect.addListener(() => {
    if (popup === port) popup = null;
    rest();
  });
});
