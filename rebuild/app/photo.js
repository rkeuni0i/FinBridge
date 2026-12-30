// 사진으로 묻기(시험): 받은 문자나 화면 사진의 글을 읽어 보여 주고, 고객이 확인하면 글 상담으로 보낸다
const photoBox = $("#photoBox"), photoPick = document.createElement("input");
photoPick.type = "file"; photoPick.accept = "image/*";
const photoClose = () => { photoBox.className = ""; photoBox.innerHTML = ""; $("#photo").classList.remove("picked"); };
$("#photo").onclick = () => {
  if (photoBox.className) return photoClose();
  $("#photo").classList.add("picked"); photoBox.className = "on";
  photoBox.innerHTML = `<b>사진으로 묻기 (시험)</b><p>받은 문자나 화면을 찍은 사진의 글을 AI가 읽습니다. 사진은 저장하지 않지만 <b>가리지 않은 채</b> OpenRouter를 거쳐 구글로 보내집니다. <b>신분증, 카드, 통장, 계좌번호가 보이는 사진은 올리지 마세요.</b></p>
    <div class="row"><button class="primary" id="pGo">사진 고르기</button><button class="ghost" id="pNo">취소</button></div>`;
  $("#pGo").onclick = () => { photoPick.value = ""; photoPick.click(); }; $("#pNo").onclick = photoClose;
};
async function photoSmall(file) {   // 긴 쪽 1600칸으로 줄이고 JPEG로 바꾼다. 찍은 곳 같은 사진 정보도 함께 지워진다
  const b = await createImageBitmap(file), k = Math.min(1, 1600 / Math.max(b.width, b.height)), c = document.createElement("canvas");
  c.width = Math.round(b.width * k); c.height = Math.round(b.height * k);
  const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(b, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.85).split(",")[1];
}
photoPick.onchange = () => photoPick.files[0] && photoRead(photoPick.files[0]);
async function photoRead(file) {
  const sid = session; photoBox.className = "on"; photoBox.innerHTML = `<div aria-live="polite">사진의 글을 읽는 중…</div>`;
  let d;
  try { d = await post("/api/photo", {image: await photoSmall(file)}); } catch { d = {error: "사진을 열지 못했습니다. 다른 사진으로 해 주세요."}; }
  if (sid !== session) return photoClose();
  if (d.error || !d["글"]) {
    photoClose(); addMsg("sys", esc(d.error ?? (d["종류"] === "신분증·카드·통장" ? "신분증·카드·통장 사진은 읽지 않습니다. 궁금한 점을 글로 적어 주세요." : "사진에서 글을 찾지 못했습니다. 더 또렷한 사진으로 하거나 글로 적어 주세요."))); return;
  }
  const message = d["종류"] === "문자·메신저";
  photoBox.innerHTML = `<b>사진에서 읽은 글</b><p>다르게 읽은 곳이 있으면 고쳐 주세요.${Object.keys(d["가린 정보"]).length ? " 개인정보로 보이는 곳은 가렸습니다." : ""}</p><textarea id="pText" rows="5" maxlength="900" aria-label="사진에서 읽은 글"></textarea>
    <input id="pAsk" maxlength="80" aria-label="물어볼 말" placeholder="무엇이 궁금하신가요?"><div class="row"><button class="primary" id="pSend">물어보기</button><button class="ghost" id="pNo">취소</button></div>`;
  $("#pText").value = d["글"]; $("#pAsk").value = message ? "이런 문자를 받았는데 사기인가요?" : "";
  $("#pNo").onclick = photoClose;
  $("#pSend").onclick = () => {
    const ask = $("#pAsk").value.trim(), text = $("#pText").value.trim(); if (!ask) return $("#pAsk").focus(); if ($("#send").disabled) return;
    photoClose(); send(`${ask}\n[${message ? "받은 문자" : "사진 속 글"}] ${text}`);
  };
}
