"""Local X-ASR streaming recognizer for 48 kHz mono audio."""

import argparse
from pathlib import Path
import sys

import numpy as np
from sherpa_onnx import OnlineRecognizer

RATE = 48000
BLOCK = RATE // 20  # 50 ms


def recognizer():
    folder = Path(__file__).parent / "model"
    return OnlineRecognizer.from_transducer(
        tokens=str(folder / "tokens.txt"),
        encoder=str(folder / "encoder.int8.onnx"),
        decoder=str(folder / "decoder.onnx"),
        joiner=str(folder / "joiner.int8.onnx"),
        num_threads=3,
        enable_endpoint_detection=True,
        rule1_min_trailing_silence=2.5,
        rule2_min_trailing_silence=1.1,
        rule3_min_utterance_length=15,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Read 48 kHz mono float32 PCM from stdin."
    )
    parser.add_argument(
        "--check", action="store_true", help="Decode generated silence offline"
    )
    args = parser.parse_args()
    r = recognizer()
    stream = r.create_stream()
    silence = np.zeros(BLOCK, dtype=np.float32)
    decoded = 0

    def consume(block):
        nonlocal decoded
        stream.accept_waveform(RATE, block)
        while r.is_ready(stream):
            r.decode_stream(stream)
            decoded += 1
            if not args.check:
                print(r.get_result(stream), flush=True)

    if not args.check:
        while raw := sys.stdin.buffer.read(BLOCK * 4):
            consume(np.frombuffer(raw, dtype=np.float32))
    for _ in range(2 * RATE // BLOCK):
        consume(silence)
    if args.check:
        if not decoded:
            raise SystemExit("No frames decoded")
        print("Offline model check passed. No microphone used.")


if __name__ == "__main__":
    main()
