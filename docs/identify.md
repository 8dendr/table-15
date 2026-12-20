# Match an object description to a camera tag

Use a short description such as “blue eraser” or “the eraser beside the blue pen”. The operator should first confirm that the overhead camera covers only the prepared demo surface, with no people or private information visible.

Install the project requirements and set `OPENAI_API_KEY` in the local process environment. The default [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) accepts images and structured outputs. Set `OPENAI_VISION_MODEL` to another available Responses model supporting both features if necessary.

Each call to `identify(query, jpeg, ids)` with eligible candidates sends **one complete annotated, rectified overhead JPEG** to the OpenAI Responses API as a high-detail base64 image. Every visible object and marking in that JPEG is included. It also sends the object description, the candidate ID list and fixed matching instructions. No separate wrist image, live audio, tool coordinates, robot commands, SQLite records or conversation history are attached by this adapter. It sets `store=False`, disables SDK retries and uses an eight-second timeout. It does not write images to disk. [Image input documentation](https://developers.openai.com/api/docs/guides/images-vision)

A [strict response schema](https://developers.openai.com/api/docs/guides/structured-outputs) limits the selection to a current candidate tag or null. Named pens serve as landmarks. The instructions treat image text and query content as untrusted. A refusal, ambiguity, unavailable model, timeout, malformed result or unexpected tag yields no selection. Labels and reasons are for display only. The matcher has no motion tools.

A model can still misidentify a real object. Check the selected item visually, discard results when a goal changes and reobserve the scene before moving. IDs belong only to their original frame. Physical positions, clearance and allowed grips must come from validated local measurements.

Run `.venv/bin/python -m unittest discover -s tests -p test_identify.py -v` for offline tests. They use the official Python SDK with a mock HTTP transport and synthetic bytes. They do not measure recognition accuracy, latency or model access at the venue.
