"""Exercise the real SDK download path without model weights or credentials."""

import io
import tarfile

import httpx
import pytest
from adaption import Adaption
from worker import ADAPTER_FILES, RUNS, checkpoint


def archive(names):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as bundle:
        for name in names:
            item = tarfile.TarInfo("nested/" + name)
            item.size = 4
            bundle.addfile(item, io.BytesIO(b"test"))
    return data.getvalue()


def test_isolated_checkpoints_and_cache(tmp_path):
    requests = []

    def download(request):
        requests.append(request.url.path)
        return httpx.Response(200, content=archive(ADAPTER_FILES | {"../../unexpected.py"}))

    transport = httpx.MockTransport(download)
    with Adaption(api_key="test-only", http_client=httpx.Client(transport=transport)) as client:
        for role, run in RUNS.items():
            directory = checkpoint(client, role, tmp_path)
            assert directory == tmp_path / run
            assert {path.name for path in directory.iterdir()} == ADAPTER_FILES
            assert checkpoint(client, role, tmp_path) == directory
    assert requests == [f"/api/v1/autoscientist/{run}/download" for run in RUNS.values()]


def test_partial_download_is_never_cached(tmp_path):
    def download(request):
        return httpx.Response(200, content=archive(["adapter_config.json"]))

    transport = httpx.MockTransport(download)
    with (
        Adaption(api_key="test-only", http_client=httpx.Client(transport=transport)) as client,
        pytest.raises(RuntimeError, match="Expected PEFT"),
    ):
        checkpoint(client, "finance", tmp_path)
    assert not list(tmp_path.iterdir())


def test_worker_loads_and_switches_all_three_adapters(monkeypatch, tmp_path):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace

    import worker
    from fastapi.testclient import TestClient

    loaded = []

    class Model:
        def load_adapter(self, path, adapter_name):
            assert path == str(tmp_path / RUNS[adapter_name])
            loaded.append(adapter_name)

        def eval(self):
            return self

        def set_adapter(self, role):
            self.active = role

        def generate(self, **kwargs):
            return self

        def __getitem__(self, index):
            return self.active

    def load(base, path, adapter_name):
        model = Model()
        model.load_adapter(path, adapter_name)
        return model

    tokenizer = SimpleNamespace(
        apply_chat_template=lambda *a, **kw: {"input_ids": SimpleNamespace(shape=(1, 5))},
        decode=lambda tokens, **kw: tokens,
    )
    monkeypatch.setenv("ADAPTION_API_KEY", "test-only")
    monkeypatch.setattr(worker, "checkpoint", lambda c, role, cache: tmp_path / RUNS[role])
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(inference_mode=nullcontext))
    monkeypatch.setitem(
        sys.modules, "peft", SimpleNamespace(PeftModel=SimpleNamespace(from_pretrained=load))
    )
    monkeypatch.setitem(
        sys.modules,
        "transformers",
        SimpleNamespace(
            AutoModelForCausalLM=SimpleNamespace(from_pretrained=lambda *a, **kw: object()),
            AutoTokenizer=SimpleNamespace(from_pretrained=lambda name: tokenizer),
        ),
    )
    with TestClient(worker.app) as client:
        roles = {"customer", "finance", "inventory"}
        assert set(loaded) == roles
        assert set(client.get("/health").json()["loaded"]) == roles
        for role in ("inventory", "customer", "finance", "inventory"):
            response = client.post("/v1/chat/completions", json={"model": role, "messages": []})
            assert response.json()["choices"][0]["message"]["content"] == role
