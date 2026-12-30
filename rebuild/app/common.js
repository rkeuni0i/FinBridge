// 고객 페이지와 상담원 페이지가 함께 쓰는 것: 아이콘, 근거 원문 창, 말풍선
document.body.insertAdjacentHTML('afterbegin', `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><symbol id="i-photo" viewBox="0 0 24 24"><path d="M4 7h4l1.5-2h5L16 7h4v12H4z"/><circle cx="12" cy="13" r="3.4"/></symbol><symbol id="i-chat" viewBox="0 0 24 24"><path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/></symbol><symbol id="i-list" viewBox="0 0 24 24"><path d="M4 19V5M4 19h16"/><path d="M8 16v-4M12.500 16V8M17 16v-6"/></symbol><symbol id="i-flow" viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/></symbol><symbol id="i-rule" viewBox="0 0 24 24"><path d="M12 4v16M7 20h10M5 7h14"/><path d="m5 7-3 7h6zM19 7l-3 7h6z"/></symbol><symbol id="i-book" viewBox="0 0 24 24"><path d="M4 5a2 2 0 0 1 2-2h14v15H6a2 2 0 0 0-2 2z"/><path d="M4 20a2 2 0 0 0 2 2h14v-4M9 7h7"/></symbol><symbol id="i-file" viewBox="0 0 24 24"><path d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/></symbol><symbol id="i-check" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></symbol><symbol id="i-wallet" viewBox="0 0 24 24"><path d="M4 7a2 2 0 0 1 2-2h11v3"/><rect x="4" y="8" width="17" height="12" rx="2"/><path d="M16.500 14h.01"/></symbol><symbol id="i-bank" viewBox="0 0 24 24"><path d="m3 9 9-5 9 5zM5 9v8M10 9v8M14 9v8M19 9v8M3 20h18"/></symbol><symbol id="i-shield" viewBox="0 0 24 24"><path d="M12 3 5 6v5c0 5 3 8 7 10 4-2 7-5 7-10V6z"/><path d="M12 8v4M12 15.500v.01"/></symbol><symbol id="i-card" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h3"/></symbol><symbol id="i-person" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.500-7 8-7s8 3 8 7"/></symbol><symbol id="i-headset" viewBox="0 0 24 24"><path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="13" width="4" height="6" rx="1.500"/><rect x="17" y="13" width="4" height="6" rx="1.500"/><path d="M19 19c0 2-2 2.500-5 2.500"/></symbol><symbol id="i-search" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></symbol><symbol id="i-receipt" viewBox="0 0 24 24"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></symbol><symbol id="i-gauge" viewBox="0 0 24 24"><path d="M4 18a9 9 0 1 1 16 0M12 14l4-5"/></symbol><symbol id="i-percent" viewBox="0 0 24 24"><path d="M19 5 5 19"/><circle cx="7" cy="7" r="2.500"/><circle cx="17" cy="17" r="2.500"/></symbol><symbol id="i-send" viewBox="0 0 24 24"><path d="M4 12 20 4l-5 16-3-7z"/></symbol><symbol id="i-plus" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></symbol><symbol id="i-clock" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></symbol><symbol id="i-coin" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M15 9.500c-.6-1-1.600-1.500-3-1.500-3.500 0-3.500 3.700 0 4s3.500 4 0 4c-1.500 0-2.500-.6-3-1.600M12 6v12"/></symbol><symbol id="i-alert" viewBox="0 0 24 24"><path d="M12 3 2 20h20zM12 10v4M12 17v.01"/></symbol><symbol id="i-lock" viewBox="0 0 24 24"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></symbol><symbol id="i-right" viewBox="0 0 24 24"><path d="m9 5 7 7-7 7"/></symbol><symbol id="i-close" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></symbol><symbol id="i-mic" viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></symbol></svg>`);
document.body.insertAdjacentHTML('beforeend', `<div id="modal"><div class="box">
  <div class="top"><div style="flex:1" id="mHead"></div><button class="ghost" id="mClose" aria-label="닫기"><svg class="ic s" aria-hidden="true"><use href="#i-close"/></svg></button></div>
  <div class="body" id="mBody"></div>

</div></div>`);
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmtUsd = v => v == null ? "–" : "$" + (v < 0.01 ? v.toFixed(5) : v.toFixed(4));
const fmtSec = v => v == null ? "–" : v.toFixed(2) + "초";
const post = (url, body = {}) => fetch(url, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)}).then(r => r.json());
const ic = (n, c = "") => `<svg class="ic ${c}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const CAT = {"일반":"wallet", "대출":"bank", "사기":"shield", "카드":"card"};
const catTag = c => `<span class="tag cat">${ic(CAT[c] ?? "chat", "s")}${esc(c ?? "담당 미정")}</span>`;
function addMsg(cls, html) {
  const d = document.createElement("div"); d.className = "msg " + cls; d.innerHTML = html;
  $("#log").appendChild(d); $("#log").scrollTop = $("#log").scrollHeight; return d;
}
// 답변 근거: 누르면 받아 둔 글에서 그 부분을 표시하고, PDF가 있으면 그 쪽을 연다
const refLink = f => `<button class="link" onclick="event.stopPropagation(); openSource(${esc(JSON.stringify(f.source))}, ${esc(JSON.stringify(f.quote))}, ${f.page ?? "null"})">${esc(f.label ?? (srcText(f.source) + " · " + f.title))}</button>`;
let fraud = null;   // 사기 자료의 이름(상담원 페이지에서만 받는다)
function srcText(sid) { if (sid.startsWith("law:")) return sid.slice(4); const s = fraud?.sources?.[sid]; return s ? `${s["기관"]} ${s["내용"]}` : sid; }
// fold: 아래에 카드가 이어지면 근거 목록은 접어 둔다
const refs = (facts, fold) => { const list = `<ol>${facts.map(f => `<li>${refLink(f)}</li>`).join("")}</ol>`;
  return !facts.length ? "" : fold ? `<details class="refs"><summary>답변 근거 ${facts.length}개</summary>${list}</details>` : `<div class="refs"><b>답변 근거</b> <span class="muted">누르면 원문이 열립니다</span>${list}</div>`; };
// ---------- source modal
function quoteRegex(q) {
  const chars = [...q.replace(/\s+/g, "")].map(c => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  return new RegExp(chars.join("\\s*"));
}
async function openSource(sid, quote, page) {
  $("#modal").classList.add("on");
  $("#mHead").innerHTML = "불러오는 중…"; $("#mBody").textContent = "";
  const d = await (await fetch("/api/source?id=" + encodeURIComponent(sid))).json();
  if (d.error) { $("#mHead").textContent = d.error; return; }
  $("#mHead").innerHTML = `<b>${esc(d["기관"])} · ${esc(d["내용"])}</b><div class="muted">
    ${d["주소"] ? `<a href="${esc(d["주소"])}" target="_blank" rel="noopener">${esc(d["주소"])}</a> · 받은 날 ${esc(d["받은 날"])}` : esc(d["파일"] ?? "")}
    ${d["유효 끝"] ? " · 유효기간 끝 " + esc(d["유효 끝"]) : ""}
    ${d["PDF"] ? `<br><a href="/api/original?id=${encodeURIComponent(sid)}${page ? "#page=" + page : ""}" target="_blank"><b>원본 PDF 열기${page ? ` (${page}쪽)` : ""}</b></a>` : ""}</div>`;
  let body = esc(d.text);
  if (quote) {
    let m = null;   // 표가 잘린 조각은 제목 줄을 되풀이해 두었으므로, 앞줄을 하나씩 빼며 찾는다
    for (let q = quote.split("\n"); q.length && !m; q = q.slice(1)) m = d.text.match(quoteRegex(q.join("\n")));
    if (m) body = esc(d.text.slice(0, m.index)) + `<mark id="hit">${esc(m[0])}</mark>` + esc(d.text.slice(m.index + m[0].length));
  }
  $("#mBody").innerHTML = body;
  const hit = $("#hit"); if (hit) hit.scrollIntoView({block:"center"});
}
$("#mClose").onclick = () => $("#modal").classList.remove("on");
document.addEventListener("keydown", e => { if (e.key === "Escape") $("#modal").classList.remove("on"); });
$("#modal").onclick = e => { if (e.target.id === "modal") $("#modal").classList.remove("on"); };
