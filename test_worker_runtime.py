"""Draft/patch workers must see the config load_prod_env set in the API process.

macOS and Windows start multiprocessing children with "spawn": the child
re-imports server.py and never runs load_prod_env, so without a hand-over it
falls back to app_config defaults (ollama#deepseek-r1:1.5b, cf_flux, no keys).
"""

import multiprocessing
import os

os.environ["TESTING"] = "True"

import server


def _child_view(snapshot, queue):
    server.restore_runtime(snapshot)
    cfg = server.baasha_pipeline_config.get()
    queue.put((cfg["primary_chatbot"], cfg["image_engine"], cfg["auth"].get("nvidia_key"),
               server.render_service_creds))


def test_spawned_worker_sees_parent_config(monkeypatch):
    cfg = server.baasha_pipeline_config.get()
    monkeypatch.setitem(cfg, "primary_chatbot", "nvidia")
    monkeypatch.setitem(cfg, "image_engine", "pollinations")
    monkeypatch.setitem(cfg, "auth", {**cfg["auth"], "nvidia_key": ["nvapi-test"]})
    monkeypatch.setattr(server, "render_service_creds", {"mode": "local"})

    ctx = multiprocessing.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(target=_child_view, args=(server.runtime_snapshot(), queue))
    proc.start()
    got = queue.get(timeout=60)
    proc.join(timeout=30)

    assert got == ("nvidia", "pollinations", ["nvapi-test"], {"mode": "local"})


def test_snapshot_is_a_copy(monkeypatch):
    snap = server.runtime_snapshot()
    snap["pipeline_config"]["image_engine"] = "changed"
    assert server.baasha_pipeline_config.get()["image_engine"] != "changed"


def test_snapshot_carries_request_url_root_for_render_webhooks():
    # the worker called request.url_root outside any request and failed to render
    with server.app.test_request_context("/draft", base_url="http://127.0.0.1:5000"):
        snap = server.runtime_snapshot()
    server.restore_runtime(snap)
    assert server.worker_url_root() == "http://127.0.0.1:5000/"


def test_worker_url_root_has_local_default():
    server.restore_runtime({**server.runtime_snapshot(), "url_root": None})
    assert server.worker_url_root() == "http://localhost:5000/"


def test_restore_none_is_a_no_op():
    before = dict(server.baasha_pipeline_config.get())
    server.restore_runtime(None)
    assert server.baasha_pipeline_config.get() == before
