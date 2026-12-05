"""Playwright's sync API is bound to the thread that started it: one browser per thread."""

import threading

from baasha_pipeline import image_search_agent as isa


def test_each_thread_gets_its_own_browser(monkeypatch):
    starts = []
    monkeypatch.setattr(isa.BrowserManager, "start", lambda self: starts.append(threading.get_ident()))
    monkeypatch.setattr(isa, "_thread_browsers", threading.local())

    seen = {}

    def worker(name):
        first = isa.get_shared_browser_manager()
        again = isa.get_shared_browser_manager()
        seen[name] = (first, again)

    threads = [threading.Thread(target=worker, args=(n,)) for n in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert seen["a"][0] is seen["a"][1]  # reused within a thread
    assert seen["b"][0] is seen["b"][1]
    assert seen["a"][0] is not seen["b"][0]  # never shared across threads
    assert len(starts) == 2
