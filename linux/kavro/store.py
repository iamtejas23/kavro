"""Settings, paired phones, TLS identity and clipboard history. Everything is private to the user (0600)."""
import datetime
import hashlib
import json
import os
import secrets
import socket
import time
import uuid
from pathlib import Path

# The snap sets KAVRO_HOME to a folder that stays put across updates.
SNAP_HOME = os.environ.get("KAVRO_HOME")
CONF = Path(SNAP_HOME, "config") if SNAP_HOME else Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kavro"
DATA = Path(SNAP_HOME, "data") if SNAP_HOME else Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "kavro"
HISTORY_LIMIT = 200
MAX_TEXT = 1_000_000


def write_private(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    os.replace(tmp, path)


class Config:
    DEFAULTS = {"clipboard": True, "notifications": True, "remote_input": True, "pinned_open": False, "notch": True}

    def __init__(self):
        self.path = CONF / "config.json"
        try:
            self.d = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.d = {}
        self.d.setdefault("id", uuid.uuid4().hex)
        self.d.setdefault("devices", {})
        for k, v in self.DEFAULTS.items():
            self.d.setdefault(k, v)
        self.save()

    def save(self):
        write_private(self.path, json.dumps(self.d, indent=1))

    def __getitem__(self, k):
        return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v
        self.save()

    @property
    def name(self):
        return socket.gethostname()

    def add_device(self, dev_id, name):
        token = secrets.token_hex(32)
        self.d["devices"][dev_id] = {"name": name, "token": hashlib.sha256(token.encode()).hexdigest(),
                                     "paired": int(time.time())}
        self.save()
        return token

    def check_device(self, dev_id, token):
        dev = self.d["devices"].get(dev_id)
        digest = hashlib.sha256(str(token).encode()).hexdigest()
        return bool(dev) and secrets.compare_digest(dev["token"], digest)

    def last_device_name(self):
        devs = sorted(self.d["devices"].values(), key=lambda d: d.get("seen", d["paired"]))
        return devs[-1]["name"] if devs else None


def identity():
    """Returns (cert_path, key_path, fingerprint_hex), creating the certificate on first run."""
    cert, key = CONF / "cert.pem", CONF / "key.pem"
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    if not (cert.exists() and key.exists()):
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID
        k = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Kavro")])
        now = datetime.datetime.now(datetime.timezone.utc)
        c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
             .serial_number(x509.random_serial_number())
             .not_valid_before(now - datetime.timedelta(days=2))
             .not_valid_after(now + datetime.timedelta(days=365 * 20))
             .sign(k, hashes.SHA256()))
        write_private(key, k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
        write_private(cert, c.public_bytes(serialization.Encoding.PEM))
    c = x509.load_pem_x509_certificate(cert.read_bytes())
    return str(cert), str(key), hashlib.sha256(c.public_bytes(serialization.Encoding.DER)).hexdigest()


class History:
    def __init__(self):
        self.path = DATA / "history.json"
        self.images = DATA / "clips"
        self.images.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            self.items = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.items = []

    def save(self):
        write_private(self.path, json.dumps(self.items))

    def _add(self, item):
        item.update(id=uuid.uuid4().hex, ts=time.time(), pin=item.get("pin", False))
        self.items.insert(0, item)
        loose = [i for i in self.items if not i["pin"]]
        for old in loose[HISTORY_LIMIT:]:
            self._drop(old)
        self.save()
        return item

    def add_text(self, text, origin):
        if not text.strip() or len(text) > MAX_TEXT:
            return None
        same = next((i for i in self.items if i["kind"] == "text" and i["text"] == text), None)
        pin = False
        if same:
            pin = same["pin"]
            self.items.remove(same)
        return self._add({"kind": "text", "text": text, "from": origin, "pin": pin})

    def add_image(self, png, origin):
        digest = hashlib.sha256(png).hexdigest()[:24]
        path = self.images / f"{digest}.png"
        same = next((i for i in self.items if i.get("file") == str(path)), None)
        pin = bool(same and same["pin"])
        if same:
            self.items.remove(same)
        write_private(path, png)
        return self._add({"kind": "image", "file": str(path), "text": "", "from": origin, "pin": pin})

    def _drop(self, item):
        self.items.remove(item)
        if item["kind"] == "image":
            Path(item["file"]).unlink(missing_ok=True)

    def remove(self, item):
        if item in self.items:
            self._drop(item)
            self.save()

    def toggle_pin(self, item):
        item["pin"] = not item["pin"]
        self.save()

    def clear(self):
        for i in [i for i in self.items if not i["pin"]]:
            self._drop(i)
        self.save()

    def search(self, q):
        q = q.lower().strip()
        hits = [i for i in self.items if not q or q in i["text"].lower() or (i["kind"] == "image" and q in "image")]
        return sorted(hits, key=lambda i: not i["pin"])
