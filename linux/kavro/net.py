"""Encrypted link to the phone. Runs an asyncio loop on its own thread; talks to the UI through on_event."""
import asyncio
import fcntl
import hashlib
import itertools
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
from pathlib import Path

from .store import DATA, SNAP_HOME, identity

PORT = int(os.environ.get("KAVRO_PORT", 48321))
CHUNK = 64 * 1024
MAX_FRAME = 8 * 1024 * 1024
ALIVE = 45


def downloads_dir():
    try:
        base = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        base = ""
    home = Path(os.environ.get("SNAP_REAL_HOME") or Path.home()) if SNAP_HOME else Path.home()
    # Inside the snap, $HOME is a private folder nobody would look in.
    lost = SNAP_HOME and Path(base).resolve().is_relative_to(home / "snap")
    d = (home / "Downloads" if not base or lost or Path(base) == home else Path(base)) / "Kavro"
    d.mkdir(parents=True, exist_ok=True)
    return d


def safe_name(name):
    name = re.sub(r"[\x00-\x1f/\\]", "_", str(name)).strip().lstrip(".")
    stem, dot, ext = name.rpartition(".")
    return (stem[:150] + dot + ext[:20] if dot else name[:150]) or "file"


def free_path(folder, name):
    p = folder / name
    for n in itertools.count(1):
        if not p.exists():
            return p
        p = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"


def local_hosts():
    """IPv4 addresses on real interfaces; container and VM bridges are useless to a phone."""
    skip = re.compile(r"^(lo|docker|br-|veth|virbr|lxc|lxd|tun|tap|zt|tailscale|cni|flannel|vmnet)")
    found = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        def ask(request, name):
            return fcntl.ioctl(s, request, struct.pack("256s", name.encode()[:15]))
        for _, name in socket.if_nameindex():
            if skip.match(name):
                continue
            try:
                up = struct.unpack("H", ask(0x8913, name)[16:18])[0] & 1  # SIOCGIFFLAGS, IFF_UP
                if up:
                    found.append(socket.inet_ntoa(ask(0x8915, name)[20:24]))  # SIOCGIFADDR
            except OSError:
                pass  # no IPv4 address
    return [a for a in found if not a.startswith("169.254.")]


def pair_code(fp, ns, nc):
    digest = hashlib.sha256(f"{fp}|{ns}|{nc}".encode()).digest()
    return f"{int.from_bytes(digest[:8], 'big') % 1_000_000:06d}"


class Closed(Exception):
    pass


class Peer:
    def __init__(self, reader, writer):
        self.r, self.w = reader, writer
        self.id = self.name = None
        self.incoming = {}

    async def read(self, limit=MAX_FRAME):
        try:
            n, kind = struct.unpack(">IB", await self.r.readexactly(5))
            if n > limit:
                raise Closed("frame too large")
            body = await self.r.readexactly(n)
        except (asyncio.IncompleteReadError, OSError, ssl.SSLError) as e:
            raise Closed(str(e))
        if kind == 1:
            if n < 4:
                raise Closed("bad chunk")
            return struct.unpack(">I", body[:4])[0], body[4:]
        try:
            msg = json.loads(body)
        except ValueError:
            raise Closed("bad json")
        if not isinstance(msg, dict) or not isinstance(msg.get("t"), str):
            raise Closed("bad message")
        return None, msg

    async def expect(self, t, timeout):
        tid, msg = await asyncio.wait_for(self.read(16384), timeout)
        if tid is not None or msg["t"] != t:
            raise Closed(f"expected {t}")
        return msg

    def write(self, msg):
        body = json.dumps(msg).encode()
        self.w.write(struct.pack(">IB", len(body), 0) + body)

    def write_chunk(self, tid, data):
        self.w.write(struct.pack(">IBI", len(data) + 4, 1, tid) + data)

    def close(self):
        for tid in list(self.incoming):
            self.drop_file(tid)
        self.w.close()

    # Receiving files
    def begin_file(self, m):
        tid, size = int(m["id"]), int(m["size"])
        purpose = m.get("for", "download")
        folder = DATA / "incoming" if purpose == "clip" else downloads_dir()
        folder.mkdir(parents=True, exist_ok=True)
        if size < 0 or shutil.disk_usage(folder).free < size + 200_000_000:
            return False
        part = folder / f".kavro-{secrets.token_hex(6)}.part"
        self.incoming[tid] = {"f": open(part, "wb"), "part": part, "folder": folder, "name": safe_name(m["name"]),
                              "size": size, "got": 0, "for": purpose, "shown": 0}
        return True

    def drop_file(self, tid):
        x = self.incoming.pop(tid, None)
        if x:
            x["f"].close()
            x["part"].unlink(missing_ok=True)

    def end_file(self, tid, ok):
        x = self.incoming.get(tid)
        if not x:
            return None
        if not ok or x["got"] != x["size"]:
            self.drop_file(tid)
            return None
        del self.incoming[tid]
        x["f"].close()
        dest = free_path(x["folder"], x["name"])
        os.replace(x["part"], dest)
        return dest, x["for"]


class Net:
    def __init__(self, config, on_event):
        self.config, self.on_event = config, on_event
        self.cert, self.key, self.fp = identity()
        self.peer = None
        self.pairing = False
        self.secret = None
        self._decision = None
        self._ids = itertools.count(1)
        self.loop = asyncio.new_event_loop()
        self.error = None

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="kavro-net").start()

    def _run(self):
        asyncio.set_event_loop(self.loop)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(self.cert, self.key)
        try:
            self.loop.run_until_complete(asyncio.start_server(self._client, "0.0.0.0", PORT, ssl=ctx,
                                                              ssl_handshake_timeout=10))
        except OSError as e:
            self.error = str(e)
            self.on_event({"t": "_error", "text": f"Port {PORT} is in use, so phones can't connect."})
        self.loop.run_forever()

    # Called from the UI thread
    def send(self, msg):
        self.loop.call_soon_threadsafe(self._send, msg)

    def _send(self, msg):
        if self.peer:
            self.peer.write(msg)

    def send_file(self, path, purpose="download"):
        asyncio.run_coroutine_threadsafe(self._send_file(Path(path), purpose), self.loop)

    def set_pairing(self, on):
        self.pairing = on
        self.secret = secrets.token_hex(16) if on else None
        if not on:
            self.decide(False)

    def decide(self, yes):
        def go():
            if self._decision and not self._decision.done():
                self._decision.set_result(yes)
        self.loop.call_soon_threadsafe(go)

    def forget(self, dev_id):
        self.config["devices"].pop(dev_id, None)
        self.config.save()

        def go():
            if self.peer and self.peer.id == dev_id:
                self.peer.write({"t": "denied"})
                self.peer.close()
        self.loop.call_soon_threadsafe(go)

    def pair_uri(self):
        from urllib.parse import quote
        return (f"kavro://pair?h={','.join(local_hosts())}&p={PORT}&f={self.fp}&s={self.secret}"
                f"&n={quote(self.config.name)}")

    # Connection handling
    async def _client(self, reader, writer):
        peer = Peer(reader, writer)
        try:
            await self._handshake(peer)
            await self._serve(peer)
        except (Closed, asyncio.TimeoutError, ConnectionError, KeyError, ValueError, TypeError, OSError):
            pass
        finally:
            peer.close()
            if self.peer is peer:
                self.peer = None
                self.on_event({"t": "_down", "name": peer.name})

    async def _handshake(self, peer):
        m = await peer.expect("hello", 10)
        peer.id = str(m["id"])[:64]
        peer.name = re.sub(r"[\x00-\x1f]", "", str(m["name"]))[:40] or "Phone"
        token = None
        if m.get("token"):
            if not self.config.check_device(peer.id, m["token"]):
                await self._deny(peer)
        elif m.get("secret"):
            if not (self.pairing and self.secret and secrets.compare_digest(self.secret, str(m["secret"]))):
                await self._deny(peer)
            self.secret = None
            token = self.config.add_device(peer.id, peer.name)
        elif m.get("ask") and self.pairing and self._decision is None:
            token = await self._pair_by_code(peer)
        else:
            await self._deny(peer)
        peer.write({"t": "welcome", "name": self.config.name, "id": self.config["id"], "token": token})
        await peer.w.drain()
        dev = self.config["devices"][peer.id]
        dev.update(name=peer.name, seen=int(time.time()))
        self.config.save()
        old, self.peer = self.peer, peer
        if old:
            old.close()
        self.on_event({"t": "_up", "name": peer.name, "id": peer.id, "new": bool(token)})

    async def _deny(self, peer):
        peer.write({"t": "denied"})
        await peer.w.drain()
        raise Closed("denied")

    async def _pair_by_code(self, peer):
        ns = secrets.token_hex(16)
        self._decision = self.loop.create_future()
        try:
            peer.write({"t": "commit", "h": hashlib.sha256(ns.encode()).hexdigest()})
            nc = str((await peer.expect("nonce", 15))["n"])
            peer.write({"t": "reveal", "n": ns})
            self.on_event({"t": "_code", "code": pair_code(self.fp, ns, nc), "name": peer.name})
            # Both people-facing confirmations are required.
            _, yes = await asyncio.wait_for(asyncio.gather(peer.expect("confirm", 120), self._decision), 120)
            if not yes:
                await self._deny(peer)
            return self.config.add_device(peer.id, peer.name)
        finally:
            self._decision = None
            self.on_event({"t": "_code_done"})

    async def _serve(self, peer):
        async def ping():
            while True:
                await asyncio.sleep(15)
                peer.write({"t": "ping"})
        pinger = asyncio.create_task(ping())
        try:
            while True:
                tid, m = await asyncio.wait_for(peer.read(), ALIVE)
                if tid is not None:
                    self._chunk(peer, tid, m)
                elif m["t"] == "file":
                    if not peer.begin_file(m):
                        self.on_event({"t": "_error", "text": "Not enough disk space for that file."})
                elif m["t"] == "file_end":
                    done = peer.end_file(int(m["id"]), m.get("ok", True))
                    if done:
                        self.on_event({"t": "_file", "path": str(done[0]), "for": done[1]})
                elif m["t"] != "ping":
                    self.on_event(m)
        finally:
            pinger.cancel()

    def _chunk(self, peer, tid, data):
        x = peer.incoming.get(tid)
        if not x:
            return
        x["got"] += len(data)
        if x["got"] > x["size"]:
            return peer.drop_file(tid)
        x["f"].write(data)
        self._progress(x, x["name"], x["got"], x["size"], False)

    def _progress(self, x, name, got, size, sending):
        now = time.monotonic()
        if size > 1_000_000 and now - x["shown"] > 0.15:
            x["shown"] = now
            self.on_event({"t": "_progress", "name": name, "part": got / size, "sending": sending})

    async def _send_file(self, path, purpose):
        peer = self.peer
        if not peer:
            return self.on_event({"t": "_error", "text": "Connect your phone to send files."})
        tid, x, sent = next(self._ids), {"shown": 0}, 0
        try:
            size = path.stat().st_size
            with open(path, "rb") as f:
                peer.write({"t": "file", "id": tid, "name": path.name, "size": size, "for": purpose})
                while data := f.read(CHUNK):
                    peer.write_chunk(tid, data)
                    await peer.w.drain()
                    sent += len(data)
                    self._progress(x, path.name, sent, size, True)
            peer.write({"t": "file_end", "id": tid, "ok": sent == size})
            await peer.w.drain()
            if purpose == "download":
                self.on_event({"t": "_sent", "name": path.name})
        except OSError as e:
            if self.peer is peer:
                peer.write({"t": "file_end", "id": tid, "ok": False})
            self.on_event({"t": "_error", "text": f"Couldn't send {path.name}: {e.strerror or 'connection lost'}."})
