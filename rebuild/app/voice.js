// 고객 페이지의 음성 상담(시험). AI와 상담하다가 상담원이 받으면 같은 연결로 상담원과 통화한다. 글은 대화창에 그대로 남는다
let voicePort = null, talk = null;   // talk: 지금 하는 음성 연결
const voiceState = (text, cls = "") => { $("#voice .state").textContent = text; $("#voice").className = "on " + cls; };
const voiceIdle = () => talk.person ? voiceState("상담원과 통화하고 있습니다", "speaking") : human ? voiceState("상담원이 통화를 연결하면 목소리가 들립니다. 지금 하신 말씀은 글로 전해집니다", "busy") : voiceState("듣고 있습니다", "hear");
function voiceAsk(called) {   // 마이크를 켜기 전에 먼저 알린다. called: 상담원이 통화를 청했다
  if (talk) return called === true ? null : voiceStop();
  $("#voice").className = "on ask";
  $("#voice").innerHTML = `<b>${called === true ? "상담원이 음성 통화를 요청했습니다" : "음성 상담 (시험)"}</b><p>${called === true || human ? "상담원과 통화합니다. 통화 내용은 AI가 글로 받아씁니다." : "AI가 듣고 답합니다."} 말소리는 그대로 OpenRouter를 거쳐 구글의 음성 AI로 보내집니다. <b>계좌번호, 비밀번호, 주민등록번호는 말하지 마세요.</b> 본인 확인은 화면의 입력창에서 합니다.</p>
    <div class="row"><button class="primary" id="vGo">${called === true ? "통화 받기" : "시작"}</button><button class="ghost" id="vNo">취소</button></div>`;
  $("#vGo").onclick = voiceStart; $("#vNo").onclick = () => { $("#voice").className = ""; };
}
async function voiceStart() {
  $("#voice").innerHTML = `<span class="dot2"></span><span class="state" aria-live="polite"></span><button class="ghost" id="vEnd">음성 끝내기</button>`;
  $("#vEnd").onclick = () => voiceStop(); voiceState("연결하는 중"); $("#mic").classList.add("picked"); listen();
  const t = talk = new Line({port: voicePort, query: {id: session, bank: $("#bank").value}, send: 16000, play: 24000, news: voiceNews,
    sound: () => { if (!t.person) voiceState("말하고 있습니다. 중간에 말씀하셔도 됩니다", "speaking"); }, quiet: () => { if (!t.busy) voiceIdle(); },
    closed: () => voiceStop("음성 연결이 끝났습니다. 글로 이어서 상담하실 수 있습니다.")});
  try { await t.open(); } catch (e) { if (talk === t) voiceStop(lineError(e)); }
}
function voiceStop(why) {
  const t = talk; if (!t) return; talk = null; t.close();
  $("#voice").className = ""; $("#mic").classList.remove("picked");
  if (why) addMsg("sys", esc(why));
}
function voiceNews(x) {
  const t = talk;
  if (x.type === "ready") { t.live = true; if (!t.playing.length) voiceIdle(); }
  if (x.type === "thinking") { t.busy = true; t.hush(); voiceState("확인하고 있습니다", "busy"); }
  if (x.type === "stop") t.hush();
  if (x.type === "warn") addMsg("sys", "음성이 글과 다르게 나왔을 수 있습니다. 화면의 글을 기준으로 봐 주세요.");
  if (x.type === "silent") addMsg("sys", "이번 답은 음성으로 읽지 못했습니다. 화면의 글을 봐 주세요.");
  if (x.type === "call") { t.person = x.on; t.busy = false; t.hush(); addMsg("sys", x.on ? "상담원과 통화가 연결됐습니다." : "상담원과의 통화가 끝났습니다."); voiceIdle(); }
  if (x.type === "human") { t.busy = false; t.hush(); human = x.on; voiceIdle(); }
  if (x.type === "end") voiceStop(x.why);
  if (x.type === "told") { t.busy = false; addMsg("user", esc(x["고객 말"])); voiceIdle(); }   // 상담원에게 글로 전했다
  if (x.type === "done") {
    t.busy = false; addMsg("user", esc(x["고객 말"]));
    if (x.error) { addMsg("err", esc(x.error)); return; }
    showVerify(human ? null : x["업무"]); show(x); queue(x);
  }
}
$("#mic").onclick = voiceAsk;
