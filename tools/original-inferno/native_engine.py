"""Load Cyclone Labs' native Transformers model from the original BF16 tensors."""

import json
import math
import mmap
import os
import re
import shutil
import struct
import threading
from unittest.mock import patch

from original_weights import CACHE, GIB, REPO, REV, SMALL, manifest, obtain

os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD", "1")
os.environ.setdefault("USE_HUB_KERNELS", "0")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
import torch
from safetensors import safe_open
from transformers import (
    AutoConfig,
    AutoTokenizer,
    Gemma4ForConditionalGeneration,
    GenerationConfig,
    TextIteratorStreamer,
)


class Engine:
    def __init__(self):
        entries = manifest()
        for entry in entries:
            if entry["rfilename"] in SMALL:
                obtain(entry)
        config = AutoConfig.from_pretrained(CACHE, local_files_only=True)
        self.tokenizer = AutoTokenizer.from_pretrained(CACHE, local_files_only=True)
        defaults = GenerationConfig.from_pretrained(CACHE, local_files_only=True)
        index = json.loads(
            (CACHE / "model.safetensors.index.json").read_text(encoding="utf-8")
        )["weight_map"]
        from accelerate import init_empty_weights

        with init_empty_weights():
            skeleton = Gemma4ForConditionalGeneration(config)
        skeleton.tie_weights()
        free, total = torch.cuda.mem_get_info()
        budget = min(free - 4 * GIB, int(total * 0.8))
        if budget < 4 * GIB:
            raise RuntimeError("Too little free GPU memory to load this model")
        gpu_bytes = sum(p.numel() * 2 for p in skeleton.parameters())
        layers = skeleton.model.language_model.layers
        cpu_layers = set()
        # Prefer middle blocks on the CPU: this checkpoint stores those in the retained shards.
        for i in [
            *range(12, min(51, len(layers))),
            *range(min(12, len(layers))),
            *range(51, len(layers)),
        ]:
            if gpu_bytes <= budget:
                break
            cpu_layers.add(i)
            gpu_bytes -= sum(p.numel() * 2 for p in layers[i].parameters())
        devices = {k: 0 for k, _ in skeleton.named_children() if k != "model"}
        devices.update(
            {
                "model." + k: 0
                for k, _ in skeleton.model.named_children()
                if k != "language_model"
            }
        )
        devices.update(
            {
                "model.language_model." + k: 0
                for k, _ in skeleton.model.language_model.named_children()
                if k != "layers"
            }
        )
        devices.update(
            {
                f"model.language_model.layers.{i}": "cpu" if i in cpu_layers else 0
                for i in range(len(layers))
            }
        )
        del skeleton
        print(
            f"Placing {len(layers) - len(cpu_layers)}/{len(layers)} language blocks on CUDA; estimated {gpu_bytes / GIB:.1f} GiB weights on GPU",
            flush=True,
        )
        state = {}
        for entry in sorted(
            (e for e in entries if e["rfilename"].endswith(".safetensors")),
            key=lambda e: e["rfilename"],
        ):
            name = entry["rfilename"]
            cached = (CACHE / name).is_file()
            transient = (
                not cached and shutil.disk_usage(CACHE).free - entry["size"] < 8 * GIB
            )
            path = obtain(entry)
            print(
                f"Placing {name} ({'transient' if transient else 'cached'})", flush=True
            )
            with safe_open(str(path), framework="pt", backend="pread") as verified:
                if set(verified.keys()) != {k for k, v in index.items() if v == name}:
                    raise ValueError(f"Checkpoint index mismatch in {name}")
            with path.open("rb") as f:
                buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
                header_len = struct.unpack_from("<Q", buf)[0]
                header = json.loads(buf[8 : 8 + header_len])
                header.pop("__metadata__", None)
                for key, desc in header.items():
                    shape = desc["shape"]
                    start, end = desc["data_offsets"]
                    if desc["dtype"] != "BF16" or end - start != 2 * math.prod(shape):
                        raise ValueError(f"Unexpected dtype or shape for {key}")
                    # A read-only mapping keeps Windows from charging the whole CPU weight set
                    # against its private commit limit. Inference reads these parameters.
                    tensor = torch.frombuffer(
                        buf,
                        dtype=torch.bfloat16,
                        count=math.prod(shape),
                        offset=8 + header_len + start,
                    ).reshape(shape)
                    layer = re.match(r"model\.language_model\.layers\.(\d+)\.", key)
                    if layer and int(layer[1]) in cpu_layers:
                        state[key] = tensor.clone() if transient else tensor
                    else:
                        state[key] = tensor.to("cuda:0")
                    del tensor
                del buf
            if transient:
                path.unlink()
        if set(state) != set(index):
            raise ValueError("Incomplete checkpoint")
        print(
            f"Finalizing the official Transformers model with {len(state)} tensors",
            flush=True,
        )
        # All GPU tensors are already allocated. A second model-sized reservation
        # for the Transformers loading allocator exceeds the Windows commit limit.
        with patch(
            "transformers.modeling_utils.caching_allocator_warmup", return_value=None
        ):
            self.model, info = Gemma4ForConditionalGeneration.from_pretrained(
                None,
                config=config,
                state_dict=state,
                generation_config=defaults,
                dtype=torch.bfloat16,
                device_map=devices,
                local_files_only=True,
                use_kernels=False,
                output_loading_info=True,
            )
        problems = {k: v for k, v in info.items() if v}
        if problems:
            raise RuntimeError(f"Original checkpoint loading report: {problems}")
        self.model.eval()
        self.model.generation_config = defaults
        self.lock = threading.Lock()
        print(
            f"Ready: {REPO}@{REV} ({len(index)} tensors), devices {set(map(str, self.model.hf_device_map.values()))}",
            flush=True,
        )

    def generate(
        self, messages, *, max_tokens=384, temperature=None, thinking=False, result=None
    ):
        encoded = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=True,
            return_tensors="pt",
            return_dict=True,
            enable_thinking=thinking,
        )
        count = encoded["input_ids"].shape[-1]
        if count >= 2048:
            raise ValueError(
                "The chat has reached the 2,048-token context. Start a new chat."
            )
        args = {
            k: v.to("cuda:0")
            for k, v in encoded.items()
            if k in ("input_ids", "attention_mask", "token_type_ids")
        }
        args["max_new_tokens"] = min(max_tokens, 2048 - count)
        if temperature is not None:
            args["do_sample"] = temperature > 0
            if temperature > 0:
                args["temperature"] = temperature
        stream = TextIteratorStreamer(
            self.tokenizer, skip_prompt=True, skip_special_tokens=True
        )
        errors = []

        def run():
            try:
                with self.lock, torch.inference_mode():
                    ids = self.model.generate(**args, streamer=stream)
                    if result is not None:
                        eos = self.model.generation_config.eos_token_id
                        stop_ids = eos if isinstance(eos, list) else [eos]
                        result["finish_reason"] = (
                            "stop" if ids[0, -1].item() in stop_ids else "length"
                        )
            except Exception as e:  # noqa: BLE001 -- deliver worker failures to the stream reader
                errors.append(e)
                stream.end()

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        yield from stream
        worker.join()
        if errors:
            raise errors[0]
