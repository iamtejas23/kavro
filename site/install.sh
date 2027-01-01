#!/bin/bash
# Installs or updates Kavro on Ubuntu 24.04 or newer, and Debian 13:
#   wget -T9 -qO- https://iamtejas23.github.io/kavro/install.sh | bash
# It downloads the latest release, installs it with apt, and opens Kavro.
set -euo pipefail

say() { printf '\033[1m%s\033[0m\n' "$*"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }

main() {
  local url=https://github.com/iamtejas23/kavro/releases/latest/download/kavro.deb root="" have dir net answer
  command -v apt-get >/dev/null || stop "Kavro needs Ubuntu 24.04 or newer, or Debian 13. This system has no apt."
  [ "$(id -u)" = 0 ] || root=sudo

  dir=$(mktemp -d); trap "rm -rf '$dir'" EXIT; chmod 755 "$dir"
  say "Downloading Kavro"
  # A short time limit, so that one unreachable server means trying the next and not waiting for minutes.
  wget -T 8 -t 4 --retry-connrefused -q --show-progress -O "$dir/kavro.deb" "$url" ||
    stop "The download didn't work. Check your internet connection, then run this again."
  dpkg-deb -f "$dir/kavro.deb" Version >/dev/null 2>&1 || stop "The download came out damaged. Please run this again."

  say "Installing version $(dpkg-deb -f "$dir/kavro.deb" Version)${root:+ (this asks for your password)}"
  $root apt-get update -qq || true
  have=$(apt-cache policy gir1.2-gtk-4.0 | sed -n 's/ *Candidate: //p')
  dpkg --compare-versions "${have:-0}" ge 4.14 || stop "This system is too old for Kavro. It needs Ubuntu 24.04 or newer, or Debian 13."
  $root env DEBIAN_FRONTEND=noninteractive apt-get install -yq "$dir/kavro.deb" >"$dir/log" 2>&1 || { tail -15 "$dir/log"; stop "apt couldn't install Kavro. The reason is above."; }

  # With a firewall on, the phone can't reach this computer until its network is let in.
  if command -v ufw >/dev/null && $root ufw status | grep -q "^Status: active" && ! $root ufw status | grep -q 48321; then
    net=$(ip -4 route show scope link | awk -v d="$(ip -4 route show default | awk '{print $5; exit}')" '$3 == d && $1 ~ "/" {print $1; exit}')
    if [ -n "$net" ] && { exec 3<>/dev/tty; } 2>/dev/null; then
      printf 'Your firewall is on. Let devices on %s reach Kavro? [y/N] ' "$net" >&3; read -r answer <&3 || answer=""
      if [[ $answer == [yY]* ]]; then $root ufw allow from "$net" to any port 48321 proto tcp
      else echo "Your phone won't connect until you run: sudo ufw allow from $net to any port 48321 proto tcp"; fi
    fi
  fi

  if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && [ -n "$root" ]; then
    pkill -u "$(id -u)" -f '^/usr/bin/python3 -I /usr/bin/kavro' || true; sleep 1
    setsid -f kavro >/dev/null 2>&1 </dev/null
    say "Done. Kavro is open at the top of your screen."
  else
    say "Done. Open Kavro from your apps."
  fi
  echo "On your phone, get the app from https://iamtejas23.github.io/kavro/"
}

main "$@"
