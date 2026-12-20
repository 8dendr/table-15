/* AudioContext resamples the microphone to 24 kHz. Post one tenth of a second at a time. */
class ScoutPCM extends AudioWorkletProcessor {
  constructor() {
    super();
    this.samples = new Int16Array(2400);
    this.index = 0;
    this.peak = 0;
  }
  process(inputs) {
    if (!inputs[0]?.[0]) return true;
    for (const sample of inputs[0][0]) {
      this.peak = Math.max(this.peak, Math.abs(sample));
      this.samples[this.index++] = Math.round(Math.max(-1, Math.min(1, sample)) * 32767);
      if (this.index === this.samples.length) {
        const buffer = this.samples.buffer;
        this.port.postMessage({ buffer, peak: this.peak }, [buffer]);
        this.samples = new Int16Array(2400);
        this.index = 0;
        this.peak = 0;
      }
    }
    return true;
  }
}
registerProcessor("scout-pcm", ScoutPCM);
