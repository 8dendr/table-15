# XREAL Air 2 Pro live captions

This Mac app transcribes English and Chinese speech from the XREAL microphone locally. It shows the transcript on the Mac and up to three recent lines on the glasses when macOS detects the Air 2 Pro as a separate display. Captions are independent of Scout voice commands and cannot move the arm.

## Install once

Use Python 3.13 with Tk on macOS. From the repository root, run

```sh
cd xreal
./setup.sh
```

If you use Homebrew and Tk is missing, install it with `brew install python@3.13 python-tk@3.13`. To choose another Tk-enabled interpreter, run `PYTHON=/path/to/python3.13 ./setup.sh`.

Setup creates a private virtual environment, installs the pinned dependencies and downloads the [134 MB X-ASR archive from sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-x-asr-480ms-streaming-zipformer-transducer-zh-en-punct-int8-2026-06-05.tar.bz2). It verifies SHA-256 hashes before installing four model files, then decodes generated silence without opening a microphone. To reuse a downloaded archive, run `./setup.sh --archive /path/to/model.tar.bz2`. See the [X-ASR project](https://github.com/Gilgamesh-J/X-ASR) for model details.

## Start captions

Connect the glasses by USB-C. For the glasses overlay, use an extended desktop and keep the Mac as the primary display. Double-click **XREAL Live Captions.command** in Finder or run this from the xreal folder.

```sh
./XREAL\ Live\ Captions.command
```

Allow microphone access when prompted. The app looks for an input named `XREAL Air 2 Pro` and opens a single 48 kHz channel. If it shows **Offline**, check the connection and microphone permissions, then relaunch. With no matching display, captions appear on the Mac alone.

- **Space** pauses or resumes the microphone.
- **Clear** empties the displayed transcript. **Copy text** places the current text on the system clipboard.
- **Esc** or **Stop & close** ends the session.

After setup, recognition runs offline without an API key. The app keeps captions in memory and does not write audio or transcripts to disk. Copied text may remain on the clipboard after closing.

## Check without speech

Run these commands in the xreal folder. The last command briefly displays a sample caption. None opens the microphone.

```sh
.venv/bin/python -m unittest -v test_input
.venv/bin/python recognize.py --check
.venv/bin/python live.py --check
```
