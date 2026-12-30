// 음성 연결: 마이크 소리를 서버로 보내고, 받은 소리를 이어서 튼다. 고객 페이지(voice.js)와 상담원 페이지가 함께 쓴다
// send, play: 보내는 소리와 받는 소리의 초당 표본 수
const lineError = e => e.name === "NotAllowedError" || e.name === "NotFoundError" ? "마이크를 쓸 수 없습니다. 브라우저에서 마이크를 허용한 뒤 다시 눌러 주세요." : "음성 연결을 시작하지 못했습니다.";
class Line {
  constructor({port, query, send, play, news, sound, quiet, closed}) { Object.assign(this, {port, query, rate: send, out: play, news, sound, quiet, closed}); this.playing = []; this.at = 0; this.live = false; this.ended = false; }
  async open() {
    this.media = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1}});
    if (this.ended) return this.close();
    this.mic = new AudioContext({sampleRate: this.rate}); this.speaker = new AudioContext({sampleRate: this.out});
    this.mic.resume(); this.speaker.resume();   // 휴대폰은 멈춘 채로 시작하기도 한다
    await this.mic.audioWorklet.addModule("/mic.js");
    if (this.ended) return this.close();
    const node = new AudioWorkletNode(this.mic, "mic");
    this.mic.createMediaStreamSource(this.media).connect(node);
    const ws = this.ws = new WebSocket((typeof this.port === "string" ? `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${this.port}` : `ws://${location.hostname}:${this.port}/`) + "?" + new URLSearchParams(this.query)); ws.binaryType = "arraybuffer";
    node.port.onmessage = e => { if (ws.readyState === 1 && this.live) ws.send(e.data); };
    ws.onmessage = e => { if (!this.ended) typeof e.data === "string" ? this.news(JSON.parse(e.data)) : this.play(e.data); };
    ws.onclose = () => { if (!this.ended) this.closed(); };
  }
  play(data) {
    const pcm = new Int16Array(data, 0, data.byteLength >> 1), now = this.speaker.currentTime; if (pcm.length < 3) return;
    if (this.person && this.at - now > 0.7) return;   // 사람과의 통화는 밀린 소리를 버리고 지금 말을 들려준다
    const b = this.speaker.createBuffer(1, pcm.length, this.out), f = b.getChannelData(0); for (let i = 0; i < pcm.length; i++) f[i] = pcm[i] / 32768;
    const s = this.speaker.createBufferSource(); s.buffer = b; s.connect(this.speaker.destination);
    this.at = Math.max(this.at, now + 0.08); s.start(this.at); this.at += b.duration; this.playing.push(s); this.sound?.();
    s.onended = () => { this.playing = this.playing.filter(x => x !== s); if (!this.ended && !this.playing.length) this.quiet?.(); };
  }
  hush() { const p = this.playing; this.playing = []; this.at = 0; p.forEach(x => { try { x.stop(); } catch {} }); }
  close() { this.ended = true; this.hush(); this.media?.getTracks().forEach(x => x.stop()); this.ws?.close(); for (const c of [this.mic, this.speaker]) if (c && c.state !== "closed") c.close(); }
}
