"""Single, bounded utterances from a chosen input. Uses the XREAL offline model."""

RATE = 48_000


def decode(samples, recognizer):
    import numpy as np

    samples = np.asarray(samples, dtype=np.float32).reshape(-1)
    if not 0 < len(samples) <= RATE * 8 or not np.isfinite(samples).all():
        raise ValueError("Choose one short, complete utterance.")
    stream = recognizer.create_stream()
    signal = np.pad(samples, (0, RATE * 2))
    for offset in range(0, len(signal), RATE // 20):
        stream.accept_waveform(RATE, signal[offset:offset + RATE // 20])
        while recognizer.is_ready(stream):
            recognizer.decode_stream(stream)
    return recognizer.get_result(stream).strip()


def model():
    from xreal.recognize import recognizer
    return recognizer()


def listen(recognizer, device):
    """No automatic input fallback. Capture in memory for one explicit request."""
    import numpy as np
    import sounddevice as sd

    candidates = [i for i, item in enumerate(sd.query_devices())
                  if item["name"] == device and item["max_input_channels"]]
    if len(candidates) != 1:
        raise ValueError(f"Select an available microphone. Could not find {device}.")
    with sd.InputStream(device=candidates[0], samplerate=RATE, channels=1,
                        dtype="float32") as mic:
        data, overrun = mic.read(4 * RATE)
    if overrun or np.max(np.abs(data[-RATE // 8:])) > .15:
        raise ValueError("Audio was clipped. Try one short command.")
    return decode(data, recognizer)
