"""Run with: python3 -m unittest discover -s linux/tests"""
import hashlib
import os
import queue
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

tmp = tempfile.mkdtemp(prefix="kavro-test-")
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
os.environ.update(XDG_CONFIG_HOME=tmp + "/c", XDG_DATA_HOME=tmp + "/d", KAVRO_PORT=str(PORT), HOME=tmp)
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from fake_phone import Phone  # noqa: E402
from kavro import net  # noqa: E402
from kavro.store import Config, History  # noqa: E402

net.downloads_dir = lambda: Path(tmp)


class Link(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q = queue.Queue()
        cls.cfg = Config()
        cls.n = net.Net(cls.cfg, cls.q.put)
        cls.n.start()
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", PORT), 1).close()
                break
            except OSError:
                time.sleep(0.1)

    def event(self, t):
        while True:
            m = self.q.get(timeout=8)
            if m["t"] == t:
                return m

    def paired(self, dev="test-phone"):
        self.n.set_pairing(True)
        p = Phone(PORT, self.n.fp, dev=dev)
        p.hello(secret=self.n.secret)
        w = p.until("welcome")
        self.event("_up")
        self.n.set_pairing(False)
        return p, w.get("token")

    def test_qr_secret_works_once_and_token_reconnects(self):
        self.n.set_pairing(True)
        secret = self.n.secret
        p = Phone(PORT)
        p.hello(secret=secret)
        token = p.until("welcome")["token"]
        again = Phone(PORT, dev="thief")
        again.hello(secret=secret)
        self.assertEqual(again.until("welcome")["t"], "denied")
        back = Phone(PORT)
        back.hello(token=token)
        self.assertEqual(back.until("welcome")["t"], "welcome")
        self.assertNotIn(token, (Path(tmp) / "c/kavro/config.json").read_text())

    def test_strangers_are_denied(self):
        self.n.set_pairing(False)
        for kw in ({}, {"ask": True}, {"token": "x"}, {"secret": "x"}):
            p = Phone(PORT, dev="stranger")
            p.hello(**kw)
            self.assertEqual(p.until("welcome")["t"], "denied", kw)

    def test_code_pairing(self):
        for answer in (True, False):
            self.n.set_pairing(True)
            p = Phone(PORT, dev=f"code-{answer}")
            p.hello(ask=True)
            commit = p.until("commit")["h"]
            p.send(t="nonce", n="cafe")
            ns = p.until("reveal")["n"]
            self.assertEqual(hashlib.sha256(ns.encode()).hexdigest(), commit)
            self.assertEqual(self.event("_code")["code"], net.pair_code(p.fp, ns, "cafe"))
            p.send(t="confirm")
            self.n.decide(answer)
            self.assertEqual(p.until("welcome")["t"], "welcome" if answer else "denied")

    def test_files_both_ways_interleave_with_messages(self):
        p, _ = self.paired("files")
        data = os.urandom(5_000_000)
        p.file("../../etc/pass\x00wd.bin", data)
        path = Path(self.event("_file")["path"])
        self.assertEqual(path.parent, Path(tmp))
        self.assertEqual(path.read_bytes(), data)
        self.n.send_file(path)
        self.n.send({"t": "clip", "text": "hé 🐈"})
        got, clip = b"", None
        while True:
            m = p.recv()
            if isinstance(m, tuple):
                got += m[1]
            elif m["t"] == "clip":
                clip = m["text"]
            elif m["t"] == "file_end":
                break
        self.assertEqual(got, data)
        self.assertEqual(clip or p.until("clip")["text"], "hé 🐈")

    def test_short_or_oversized_files_are_discarded(self):
        p, _ = self.paired("bad")
        p.file("short.bin", b"abc", size=10)
        p.file("long.bin", b"abcdef", size=2, tid=8)
        p.send(t="marker")
        self.event("marker")
        self.assertFalse(list(Path(tmp).glob("*short*")) + list(Path(tmp).glob("*long*")) + list(Path(tmp).glob(".kavro*")))

    def test_unpair_disconnects_and_revokes(self):
        p, token = self.paired("gone")
        self.n.forget("gone")
        self.assertEqual(p.until("denied")["t"], "denied")
        q = Phone(PORT, dev="gone")
        q.hello(token=token)
        self.assertEqual(q.until("welcome")["t"], "denied")


class Store(unittest.TestCase):
    def test_history(self):
        h = History()
        for i in range(210):
            h.add_text(f"item {i}", "x")
        self.assertEqual(len(h.items), 200)
        h.toggle_pin(h.items[-1])
        h.add_text("item 209", "x")
        self.assertEqual(sum(i["text"] == "item 209" for i in h.items), 1)
        h.clear()
        self.assertEqual(len(h.items), 1)
        self.assertEqual(h.path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
