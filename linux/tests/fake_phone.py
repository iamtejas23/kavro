"""A scripted phone. Used by the tests and for trying the panel without a device."""
import hashlib
import json
import socket
import ssl
import struct


class Phone:
    def __init__(self, port, fp=None, name="Pixel 9", host="127.0.0.1", dev="test-phone"):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        self.s = ctx.wrap_socket(socket.create_connection((host, port), 5))
        self.s.settimeout(10)
        self.fp = hashlib.sha256(self.s.getpeercert(True)).hexdigest()
        assert fp in (None, self.fp), "fingerprint mismatch"
        self.name, self.dev = name, dev

    def send(self, **m):
        b = json.dumps(m).encode()
        self.s.sendall(struct.pack(">IB", len(b), 0) + b)

    def _exact(self, n):
        b = b""
        while len(b) < n:
            d = self.s.recv(n - len(b))
            if not d:
                raise EOFError
            b += d
        return b

    def recv(self):
        n, k = struct.unpack(">IB", self._exact(5))
        b = self._exact(n)
        return json.loads(b) if k == 0 else (struct.unpack(">I", b[:4])[0], b[4:])

    def until(self, t):
        while True:
            m = self.recv()
            if isinstance(m, dict) and m["t"] in (t, "denied"):
                return m

    def hello(self, **kw):
        self.send(t="hello", v=1, id=self.dev, name=self.name, **kw)

    def file(self, name, data, purpose="download", tid=7, size=None):
        self.send(t="file", id=tid, name=name, size=len(data) if size is None else size, **{"for": purpose})
        for i in range(0, len(data), 60000):
            c = data[i:i + 60000]
            self.s.sendall(struct.pack(">IBI", len(c) + 4, 1, tid) + c)
        self.send(t="file_end", id=tid, ok=True)
