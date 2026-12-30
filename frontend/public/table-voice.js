// Capture mono PCM off the UI thread. Each packet is 200 ms at 16 kHz.
class TableVoice extends AudioWorkletProcessor {
  constructor() {
    super();
    this.reset();
  }
  reset() {
    this.frame = new Int16Array(3200);
    this.index = this.phase = this.sum = this.count = this.energy = 0;
  }
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (!channel) return true;
    for (const sample of channel) {
      this.sum += sample;
      this.count++;
      this.phase += 16000;
      if (this.phase < sampleRate) continue;
      this.phase -= sampleRate;
      const value = Math.max(-1, Math.min(1, this.sum / this.count));
      this.sum = this.count = 0;
      this.energy += value * value;
      this.frame[this.index++] = value * 32767;
      if (this.index === this.frame.length) {
        if (this.energy / this.index > 0.000009) this.port.postMessage(this.frame, [this.frame.buffer]);
        this.reset();
      }
    }
    return true;
  }
}
registerProcessor("table-voice", TableVoice);
