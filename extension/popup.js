const $ = (id) => document.getElementById(id);
const port = chrome.runtime.connect();
const tell = (name, data = {}) => port.postMessage({ do: name, ...data });
const APP_PAGE = "https://github.com/philpd85/Youtube-downloader/releases/latest";

// The video in the current tab as a plain link, or "" on any other page
function videoLink(address) {
  try {
    const u = new URL(address);
    const id = u.hostname === "youtu.be" ? u.pathname.slice(1)
      : !/(^|\.)youtube\.com$/.test(u.hostname) ? ""
      : u.pathname === "/watch" ? u.searchParams.get("v")
      : u.pathname.match(/^\/(?:shorts|live|embed)\/([^/]+)/)?.[1];
    return /^[\w-]{11}$/.test(id || "") ? "https://www.youtube.com/watch?v=" + id : "";
  } catch {
    return "";
  }
}

const size = (n) => n >= 1e9 ? (n / 1e9).toFixed(2) + " GB" : Math.max(n / 1e6, 0.1).toFixed(1) + " MB";
function time(s) {
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, p = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${p(m)}:${p(s % 60)}` : `${m}:${p(s % 60)}`;
}

let listed = "";
port.onMessage.addListener((s) => {
  const idle = !s.busy, v = s.video;
  if (document.activeElement !== $("url") && s.url) $("url").value = s.url;
  $("url").disabled = $("go-find").disabled = !idle;
  $("missing").hidden = !s.missing;
  $("video").hidden = !v;
  $("footer").hidden = s.missing;

  if (v) {
    $("title").textContent = v.title;
    $("meta").textContent = [v.channel, v.duration && time(v.duration)].filter(Boolean).join("  ·  ");
    if (v.picture) $("picture").src = v.picture; else $("picture").removeAttribute("src");
    document.querySelector(`[name=kind][value=${s.audio ? "audio" : "video"}]`).checked = true;
    document.querySelector("[name=kind][value=video]").disabled = v.choices.every((c) => c.audio);
    $("quality-label").textContent = s.audio ? "Format" : "Quality";
    const key = s.url + s.audio;
    if (key !== listed) {           // don't rebuild an open menu on every update
      listed = key;
      $("quality").replaceChildren(...v.choices.flatMap((c, i) => c.audio === s.audio
        ? [new Option(c.label + (c.size ? "   about " + size(c.size) : ""), i)] : []));
    }
    $("quality").value = s.choice;
    $("kind").disabled = $("quality").disabled = !idle;
  } else {
    listed = "";
  }

  $("folder").textContent = s.folder ? "Save to  " + s.folder : "";
  $("folder").title = s.folder;
  $("change").disabled = !idle || !s.folder;
  const downloading = s.busy === "download";
  $("download").textContent = downloading ? "Cancel" : "Download";
  $("download").disabled = downloading ? s.cancelling || s.bar === null : !idle || !v || !s.folder;
  $("download").onclick = () => tell(downloading ? "cancel" : "download");
  if (s.bar === null) $("bar").removeAttribute("value"); else $("bar").value = s.bar;
  $("status").textContent = s.message;
  $("status").classList.toggle("error", s.error);
  $("reveal").hidden = !s.saved;
});

$("find").onsubmit = (e) => {
  e.preventDefault();
  const url = $("url").value.trim();
  $("url").blur();
  if (url) tell("fetch", { url });
};
$("kind").onchange = (e) => tell("audio", { on: e.target.value === "audio" });
$("quality").onchange = (e) => tell("choice", { index: Number(e.target.value) });
$("change").onclick = () => tell("folder");
$("reveal").onclick = () => tell("reveal");
$("get").onclick = () => chrome.tabs.create({ url: APP_PAGE });

chrome.tabs.query({ active: true, currentWindow: true }).then(([tab]) => {
  tell("open", { url: videoLink(tab?.url || "") });
});
