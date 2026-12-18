"""One shared Qwen base with three isolated LoRA adapters, served only inside Compose."""

import os
import shutil
import tarfile
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

RUNS = {
    "inventory": "a277216a-1a44-4c28-aeb7-a0707f670f04",
    "customer": "8f211af9-3704-4c3e-a516-af470bdb3652",
    "finance": "ff0007ed-ba1e-4b61-96ce-28fb437570de",
}
BASE = "Qwen/Qwen3.5-2B"
LOCK = Lock()
ADAPTER_FILES = {"adapter_config.json", "adapter_model.safetensors"}


def checkpoint(client, role, cache):
    run = RUNS[role]
    target = cache / run
    if all((target / name).is_file() for name in ADAPTER_FILES):
        return target
    with tempfile.TemporaryDirectory(dir=cache) as work:
        archive = Path(work) / "model.tar.gz"
        with (
            client.autoscientist.with_streaming_response.download(
                run, timeout=600
            ) as response,
            archive.open("wb") as out,
        ):
            for chunk in response.iter_bytes():
                out.write(chunk)
        # Only copy the two adapter files, never archive paths or executable code.
        files = Path(work) / "adapter"
        files.mkdir()
        with tarfile.open(archive) as bundle:
            for member in bundle:
                name = Path(member.name).name
                if member.isfile() and name in ADAPTER_FILES:
                    with (
                        bundle.extractfile(member) as src,
                        (files / name).open("xb") as dst,
                    ):
                        shutil.copyfileobj(src, dst)
        if not all((files / name).is_file() for name in ADAPTER_FILES):
            raise RuntimeError(f"Expected PEFT LoRA files for {role}")
        files.rename(target)
    return target


@asynccontextmanager
async def lifespan(app):
    from adaption import Adaption
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    with Adaption(api_key=os.environ.pop("ADAPTION_API_KEY")) as client:
        paths = {role: checkpoint(client, role, Path("/cache")) for role in RUNS}
    app.state.tokenizer = AutoTokenizer.from_pretrained(BASE)
    base = AutoModelForCausalLM.from_pretrained(
        BASE, dtype="auto", use_safetensors=True
    )
    model = PeftModel.from_pretrained(
        base, str(paths["customer"]), adapter_name="customer"
    )
    for role, path in paths.items():
        if role != "customer":
            model.load_adapter(str(path), adapter_name=role)
    app.state.model = model.eval()
    yield


app = FastAPI(lifespan=lifespan)


class Request(BaseModel):
    model: Literal["customer", "finance", "inventory"]
    messages: list[dict[str, str]]


@app.get("/health")
def health():
    return {"loaded": list(RUNS)}


@app.post("/v1/chat/completions")
def review(request: Request):
    import torch

    tokenizer = app.state.tokenizer
    model = app.state.model
    tokens = tokenizer.apply_chat_template(
        request.messages,
        tokenize=True,
        add_generation_prompt=True,
        enable_thinking=False,
        return_tensors="pt",
        return_dict=True,
    )
    length = tokens["input_ids"].shape[-1]
    if length > 8192:
        raise HTTPException(413, "Shop context exceeds local review capacity")
    # set_adapter mutates the shared model. Hold the lock through generation.
    with LOCK, torch.inference_mode():
        model.set_adapter(request.model)
        output = model.generate(**tokens, max_new_tokens=128, do_sample=False)
    text = tokenizer.decode(output[0, length:], skip_special_tokens=True).strip()
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}
