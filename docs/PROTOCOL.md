# Kavro protocol, version 1

The computer listens on TCP 48321 (TLS 1.2+). The phone connects. Nothing leaves the local network.

**Frames.** `u32 length | u8 type | payload`. Type 0 is a UTF-8 JSON object with a `t` field. Type 1 is a
file chunk: `u32 transfer id | bytes`. Chunks interleave with JSON, so a big file never blocks a message.

**Identity.** The computer has a self-signed certificate. The phone pins its SHA-256 fingerprint at pairing and
refuses any other. The phone proves itself with a random 256-bit token issued at pairing, sent only
inside the pinned session. The computer stores just the token's hash.

**Pairing by QR.** `kavro://pair?h=<hosts>&p=<port>&f=<fingerprint>&s=<one-time secret>&n=<name>`.
The phone pins `f` before connecting, then sends `s`. The secret works once, only while the pairing page is open.

**Pairing by code.** For when the camera is no help:
1. phone -> `hello {ask:true}`; computer -> `commit {h: sha256(nS)}`
2. phone -> `nonce {n: nC}`; computer -> `reveal {n: nS}`
3. both show `sha256(fingerprint | nS | nC) mod 10^6`; the user confirms on both sides.

Because the computer commits before seeing the phone's nonce, someone in the middle gets one guess in a million.

**Messages**

| From | `t` | Meaning |
|---|---|---|
| both | `clip {text}` | Put text on the other clipboard |
| both | `file {id,name,size,for}` … chunks … `file_end {id,ok}` | `for` is `download`, `clip` or `photo` |
| both | `url {url}` | Open a link |
| both | `ring {on}` | Make the other device findable |
| both | `ping` | Every 15 s; silent for 45 s means gone |
| phone | `state`, `notif`, `notif_gone`, `sms_threads`, `sms_msgs`, `sms_new`, `sms_changed`, `sms_result`, `photos`, `pmedia` | Phone state |
| phone | `cmedia {cmd}`, `input {…}`, `lock` | Control the computer |
| computer | `sms_list`, `sms_open`, `sms_send`, `notif_dismiss`, `notif_reply`, `photos_list`, `photo_get`, `pmedia {cmd}` | Requests |
| computer | `cmedia {title,artist,playing}` | What the computer is playing |
