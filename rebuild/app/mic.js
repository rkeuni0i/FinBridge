// 마이크 소리를 16kHz 16비트로 바꿔 40ms씩 보낸다
class Mic extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Int16Array(640); this.n = 0; }
  process(inputs) {
    const x = inputs[0][0];
    if (x) for (const v of x) {
      this.buf[this.n++] = Math.max(-1, Math.min(1, v)) * 32767;
      if (this.n === 640) { this.port.postMessage(this.buf.buffer.slice(0)); this.n = 0; }
    }
    return true;
  }
}
registerProcessor("mic", Mic);
