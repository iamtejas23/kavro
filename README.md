<p align="center">
  <img src="docs/images/banner.png" alt="Kavro. Your phone, in your Linux top bar. A pixel-art cat sits on a rooftop above a city at night.">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Ubuntu-24.04-000000?style=flat-square&logo=ubuntu&logoColor=white" alt="Ubuntu 24.04">
  <img src="https://img.shields.io/badge/Android-10%2B-000000?style=flat-square&logo=android&logoColor=0CCE6B" alt="Android 10 or newer">
  <img src="https://img.shields.io/badge/GTK-4-000000?style=flat-square&logo=gtk&logoColor=white" alt="GTK 4">
  <img src="https://img.shields.io/badge/Kotlin-Compose-000000?style=flat-square&logo=kotlin&logoColor=white" alt="Kotlin and Compose">
  <img src="https://img.shields.io/badge/cloud-none-000000?style=flat-square" alt="No cloud">
</p>

<p align="center">
  <b>Move the mouse to the top of the screen. A notch slides out. Click it, and your phone is there.</b><br>
  Clipboard, texts, notifications, photos and files, over your own Wi-Fi. No account, no server.
</p>

<p align="center">
  <img src="docs/images/kavro.gif" width="720" alt="The notch slides out of the GNOME top bar, springs open into a black panel, shows messages and then photos, and closes.">
</p>

<p align="center">
  <a href="#what-it-does">What it does</a> ·
  <a href="#install">Install</a> ·
  <a href="#pair-your-phone">Pair</a> ·
  <a href="#shortcuts-and-commands">Shortcuts</a> ·
  <a href="#how-it-stays-private">Privacy</a> ·
  <a href="#limits">Limits</a> ·
  <a href="#build-it-yourself">Build</a>
</p>

## What it does

| | | |
|:-:|---|---|
| <img src="docs/images/icons/clipboard.png" width="56" alt=""> | **Clipboard** | Copy on Linux, paste on your phone. One tap sends it the other way. Text and images stay in a history you can search. |
| <img src="docs/images/icons/messages.png" width="56" alt=""> | **Messages** | Read and answer SMS from your keyboard. |
| <img src="docs/images/icons/notifications.png" width="56" alt=""> | **Notifications** | See them, reply, or dismiss them on both devices. Sign-in codes get their own copy button. |
| <img src="docs/images/icons/photos.png" width="56" alt=""> | **Photos** | Your recent shots, one click from your Downloads folder. |
| <img src="docs/images/icons/files.png" width="56" alt=""> | **Files** | Drop files on the notch. From the phone, use the share menu. |
| <img src="docs/images/icons/trackpad.png" width="56" alt=""> | **Trackpad** | Your phone moves the pointer, scrolls and types. |
| <img src="docs/images/icons/media.png" width="56" alt=""> | **Media** | Play, pause and skip, in both directions. |
| <img src="docs/images/icons/find.png" width="56" alt=""> | **Find** | Ring your phone from the computer, or your computer from the phone. |
| <img src="docs/images/icons/lock.png" width="56" alt=""> | **Lock** | Lock the computer from your phone. |

## On Linux

The notch stays hidden until the mouse comes near, or until it has something to say.

<p align="center">
  <img src="docs/images/panel-notch.png" width="400" alt="The notch with the cat's face and a green dot, hanging from the top bar">
  <img src="docs/images/panel-says.png" width="400" alt="The notch, wider, saying: Copied from Pixel 9">
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/panel-clipboard.png" alt="Clipboard history with text, a link and an image"><br><b>Clipboard.</b> Search it, pin what you need again.</td>
    <td width="50%"><img src="docs/images/panel-notifications.png" alt="Phone notifications with a reply field and a button that copies a sign-in code"><br><b>Notifications.</b> Reply, or copy the code.</td>
  </tr>
  <tr>
    <td><img src="docs/images/panel-messages.png" alt="A list of text conversations"><br><b>Messages.</b> Your conversations, with names.</td>
    <td><img src="docs/images/panel-chat.png" alt="One conversation with a field to write an answer"><br><b>Chat.</b> Type with a real keyboard.</td>
  </tr>
  <tr>
    <td><img src="docs/images/panel-photos.png" alt="A grid of recent photos from the phone"><br><b>Photos.</b> Click one to save it.</td>
    <td><img src="docs/images/panel-settings.png" alt="Kavro's settings"><br><b>Settings.</b> Each part has its own switch.</td>
  </tr>
</table>

## On Android

The cat is awake and the city is lit while your computer is connected. When it is away, the cat sleeps and the lights go out.

<p align="center">
  <img src="docs/images/phone.png" alt="Three phone screens: home with the cat on a roof, the trackpad with a keyboard, and the permissions with a Disallow button each">
</p>

You decide what the computer can see. Notifications, messages and photos each have an **Allow** and a **Disallow** button, and Disallow takes effect at once: the phone stops sending, and the computer clears what it was showing.

## Install

**Linux** (Ubuntu 24.04 or newer, Debian 13)

Paste this in a terminal. It installs the latest version, or updates the one you have:

```bash
wget -T9 -qO- https://iamtejas23.github.io/kavro/install.sh | bash
```

Or do it by hand. Download [kavro.deb](https://github.com/iamtejas23/kavro/releases/latest/download/kavro.deb), then run this in the folder you saved it in:

```bash
sudo apt install ./kavro.deb
```

If your firewall is on and you installed by hand, let your home network reach Kavro. Change the address range if yours is different:

```bash
sudo ufw allow from 192.168.1.0/24 to any port 48321 proto tcp
```

**Android**

Download [kavro.apk](https://github.com/iamtejas23/kavro/releases/latest/download/kavro.apk) on your phone, open it, and allow your browser to install apps. If Play Protect blocks it, install it with a USB cable:

```bash
adb install kavro.apk
```

Play Protect is careful with apps from outside the Play Store that ask for SMS and notification access. If a switch is greyed out as a *restricted setting*, open Kavro's App info, tap the three dots, then **Allow restricted settings**.

## Pair your phone

1. Put both devices on the same Wi-Fi.
2. On the computer, run `kavro pair`.
3. Scan the code with Kavro on your phone. Without a camera, pick the computer from the list and compare six digits.

<p align="center">
  <img src="docs/images/pairing.png" alt="Three phone screens: finding the computer, comparing the six digits, and connected">
</p>

## Shortcuts and commands

| Keys | |
|---|---|
| <kbd>Super</kbd> + <kbd>C</kbd> | Open Kavro from anywhere. Turn it on in Settings. |
| <kbd>Ctrl</kbd> + <kbd>1</kbd> … <kbd>4</kbd> | Clipboard, Messages, Notifications, Photos |
| <kbd>↓</kbd> | From the search field to the results |
| <kbd>Esc</kbd> | Go back, or close |

| Command | |
|---|---|
| `kavro` | Open or close the panel |
| `kavro pair` | Pair a phone |
| `kavro send FILE…` | Send files to your phone |
| `kavro --background` | Start without opening the panel |

## How it stays private

Your phone and your computer talk straight to each other. Nothing passes through a server, because there isn't one.

<p align="center">
  <img src="docs/images/privacy.png" alt="Pairing, once. 1: the computer shows a code with its fingerprint and a one-time secret. 2: the phone connects, encrypted, and only to that fingerprint. 3: the phone sends the secret, which works once. 4: the computer gives the phone its own random key. Below: no server, encrypted with TLS, and you choose what is shared.">
</p>

- The connection is encrypted with TLS, and the phone refuses any computer with a different certificate.
- The computer keeps only a hash of the phone's key.
- Clipboard history is stored in `~/.local/share/kavro` on your computer.

The wire format is described in [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Limits

- **Phone to Linux clipboard takes one tap.** Android doesn't let apps read the clipboard in the background. Use the button in the app, the Quick Settings tile, or select text and choose *Send to computer*.
- **SMS only.** MMS and RCS chats don't appear.
- **Same network only.** Kavro doesn't work over mobile data.
- **Tested on GNOME with X11.** On Wayland it runs through XWayland, which hasn't been tested yet.

## Build it yourself

| Folder | |
|---|---|
| [`linux/`](linux) | The panel: Python, GTK 4 and libadwaita |
| [`android/`](android) | The phone app: Kotlin and Jetpack Compose |
| [`brand/`](brand) | `sprites.py` draws the cat and the app icons |
| [`docs/`](docs) | The protocol, and the scripts behind every picture on this page |
| [`tests/`](tests) | Drives the real phone app against the real Linux code |

GitHub Actions builds and tests both apps on every push. The APK comes out unsigned; sign it with your own key using `android/sign.sh`.

```bash
python3 -m unittest discover -s linux/tests   # connection and security
linux/packaging/build-deb.sh                  # dist/kavro_<version>_all.deb
cd android && ./gradlew :app:assembleRelease  # unsigned APK
```

Every push also opens the notch and panel on a real GNOME desktop, and runs the phone app on a virtual Android 15 phone: pairing, clipboard, SMS, notifications, files, photos, trackpad, Disallow, reconnecting and media.

### Releases

Run the [Release workflow](https://github.com/iamtejas23/kavro/actions/workflows/release.yml) with a version such as `0.5.0`, or push a tag such as `v0.5.0`. It builds both apps with that version, runs every test, signs the APK and publishes a [release](https://github.com/iamtejas23/kavro/releases). The [landing page](https://iamtejas23.github.io/kavro/#versions) reads its versions and links from there.

The screenshots use demo data. Nobody in them is real.

## Licence

Kavro is open source under the [MIT licence](LICENSE).

## Thanks

[Figtree](https://github.com/erikdkennedy/figtree) (SIL Open Font License), [QR Code generator](https://www.nayuki.io/page/qr-code-generator-library) by Project Nayuki (MIT) and [ZXing Android Embedded](https://github.com/journeyapps/zxing-android-embedded) (Apache 2.0).
