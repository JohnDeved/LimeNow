"""Loopback browser and terminal chat for the original Cyclone Labs checkpoint."""

import argparse
import json
import os
import time
import uuid
from pathlib import Path

os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
os.environ["GRADIO_TEMP_DIR"] = str(
    Path(os.environ["USERPROFILE"])
    / "Downloads"
    / "GlitteringInferno"
    / "original"
    / "gradio-temp"
)
from native_engine import REPO, REV, Engine


def web(engine, port):
    import gradio as gr
    import uvicorn
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import StreamingResponse

    app = FastAPI(docs_url=None, redoc_url=None)

    @app.get("/v1/models")
    def models():
        return {
            "object": "list",
            "data": [
                {
                    "id": REPO,
                    "object": "model",
                    "owned_by": "Cyclone-Labs",
                    "revision": REV,
                    "dtype": "bfloat16",
                }
            ],
        }

    @app.post("/v1/chat/completions")
    async def api(request: Request):
        data = await request.json()
        if not isinstance(data, dict):
            raise HTTPException(400, "Expected a JSON object")
        messages = data.get("messages")
        if (
            data.get("model", REPO) != REPO
            or not isinstance(messages, list)
            or not messages
        ):
            raise HTTPException(
                400, "Expected the original model and a nonempty message list"
            )
        if any(
            not isinstance(m, dict)
            or m.get("role") not in {"user", "system", "assistant"}
            or not isinstance(m.get("content"), str)
            for m in messages
        ):
            raise HTTPException(400, "This chat accepts text messages")
        try:
            limit = int(data.get("max_tokens", 384))
            temp = (
                float(data["temperature"])
                if data.get("temperature") is not None
                else None
            )
            if limit < 1 or (temp is not None and not 0 <= temp <= 5):
                raise ValueError()
        except (TypeError, ValueError):
            raise HTTPException(400, "Invalid sampling parameters")
        result = {}
        output = engine.generate(
            messages, max_tokens=limit, temperature=temp, result=result
        )
        ident = "chatcmpl-" + uuid.uuid4().hex
        common = {"id": ident, "created": int(time.time()), "model": REPO}
        if data.get("stream"):

            def chunks():
                for word in output:
                    yield (
                        "data: "
                        + json.dumps(
                            {
                                **common,
                                "object": "chat.completion.chunk",
                                "choices": [
                                    {
                                        "index": 0,
                                        "delta": {"content": word},
                                        "finish_reason": None,
                                    }
                                ],
                            }
                        )
                        + "\n\n"
                    )
                yield (
                    "data: "
                    + json.dumps(
                        {
                            **common,
                            "object": "chat.completion.chunk",
                            "choices": [
                                {
                                    "index": 0,
                                    "delta": {},
                                    "finish_reason": result["finish_reason"],
                                }
                            ],
                        }
                    )
                    + "\n\ndata: [DONE]\n\n"
                )

            return StreamingResponse(chunks(), media_type="text/event-stream")
        import asyncio

        answer = await asyncio.to_thread("".join, output)
        return {
            **common,
            "object": "chat.completion",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": answer},
                    "finish_reason": result["finish_reason"],
                }
            ],
        }

    def respond(message, history):
        messages = []
        for m in history:
            content = m["content"]
            if isinstance(content, list):
                content = "".join(x["text"] for x in content if x.get("type") == "text")
            messages.append({"role": m["role"], "content": content})
        messages.append({"role": "user", "content": message})
        text = ""
        for chunk in engine.generate(messages):
            if chunk:
                text += chunk
                yield text

    ui = gr.ChatInterface(respond, title="Glittering Inferno 31B", save_history=True)
    gr.mount_gradio_app(app, ui, path="/", show_error=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--web", action="store_true")
    parser.add_argument("--port", type=int, default=18764)
    args = parser.parse_args()
    engine = Engine()
    if args.web:
        web(engine, args.port)
    else:
        history = []
        while True:
            try:
                msg = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if msg == "/exit":
                break
            if msg == "/clear":
                history.clear()
                continue
            if not msg:
                continue
            history.append({"role": "user", "content": msg})
            pieces = []
            for piece in engine.generate(history):
                print(piece, end="", flush=True)
                pieces.append(piece)
            print()
            history.append({"role": "assistant", "content": "".join(pieces)})
