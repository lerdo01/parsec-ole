#!/bin/sh
# Interactive installer for an extracted Linux x86_64 release or source checkout.
# Supports Debian/Ubuntu (apt), Arch/CachyOS (pacman), Fedora/RHEL (dnf) and openSUSE (zypper).
set -eu
cd "$(dirname "$0")"
case "${1:-}" in --check) check=1;; '') check=0;; *) echo 'Usage: ./install.sh [--check]' >&2; exit 2;; esac
[ "$(id -u)" != 0 ] || { echo 'Run this as your normal desktop user, not with sudo.' >&2; exit 2; }
[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || { echo 'This installer supports Linux x86_64 only.' >&2; exit 2; }
. /etc/os-release

# Detect distro family by ID / ID_LIKE
distro_match="${ID:-} ${ID_LIKE:-}"
family=""
case " $distro_match " in
    *" debian "*|*" ubuntu "*|*" pop "*|*" linuxmint "*) family="debian" ;;
    *" arch "*|*" cachyos "*|*" manjaro "*|*" endeavouros "*|*" garuda "*) family="arch" ;;
    *" fedora "*|*" rhel "*|*" centos "*|*" nobara "*) family="fedora" ;;
    *" suse "*|*" opensuse "*|*" opensuse-tumbleweed "*|*" opensuse-leap "*) family="suse" ;;
esac
[ -n "$family" ] || { echo "Unsupported distribution: ${PRETTY_NAME:-unknown} (ID=${ID:-?}, ID_LIKE=${ID_LIKE:-?}). Manual installation required." >&2; exit 2; }

for cmd in sudo systemctl python3; do command -v "$cmd" >/dev/null || { echo "Missing required command: $cmd" >&2; exit 2; }; done
[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ] || { echo 'Run from a terminal in your graphical desktop session.' >&2; exit 2; }

if [ "$check" = 1 ]; then
    echo "Platform: ${PRETTY_NAME:-unknown} / $(uname -m) (family: $family)"
    if [ -x bin/open-parsecd ] && [ -x bin/open-parsec-probe ]; then
        echo 'Release binaries: available'
    else
        echo 'Source checkout: Cargo is required to build the host'
    fi
    if command -v nvidia-smi >/dev/null 2>&1; then
        echo 'GPU hint: NVIDIA detected (NVENC/CUDA)'
    elif [ -e /dev/dri/renderD128 ]; then
        echo 'GPU hint: DRM render node detected (AMD/Intel VA-API + Vulkan)'
    fi
    echo 'Preflight passed. No changes made.'
    exit 0
fi

printf '\nOpen Parsec setup (%s)\n' "$family"
printf 'Dependencies, application launcher and automatic hosting will be installed.\n'
printf 'The active local installer account can apply settings, change display modes and restart hosting without a password via polkit.\n'
printf 'Drivers, display modes and desktop automatic login are not changed.\n\n'

sudo -v

case "$family" in
    debian)
        sudo apt-get update
        sudo apt-get install -y pkexec polkitd python3-gi gir1.2-gtk-3.0 libayatana-appindicator3-1 desktop-file-utils libvulkan1 libegl1 libgbm1 libpulse0 libopus0 libssl3t64 ca-certificates xterm
        ;;
    arch)
        sudo pacman -S --needed --noconfirm polkit python-gobject gtk3 libayatana-appindicator desktop-file-utils vulkan-icd-loader libglvnd mesa libpulse opus openssl ca-certificates libva
        ;;
    fedora)
        sudo dnf install -y polkit python3-gobject gtk3 libayatana-appindicator-gtk3 desktop-file-utils vulkan-loader mesa-libEGL mesa-libgbm pulseaudio-libs opus openssl ca-certificates libva
        ;;
    suse)
        sudo zypper --non-interactive install polkit python3-gobject python3-gobject-Gdk gtk3 typelib-1_0-Gtk-3_0 libayatana-appindicator3-1 desktop-file-utils libvulkan1 libEGL1 libgbm1 libpulse0 libopus0 openssl ca-certificates libva2
        ;;
esac

if [ ! -x bin/open-parsecd ] || [ ! -x bin/open-parsec-probe ]; then
    command -v cargo >/dev/null || { echo 'Install Rust with https://rustup.rs, then run ./install.sh again. Release archives include binaries and do not need Rust.' >&2; exit 2; }
    case "$family" in
        debian) sudo apt-get install -y build-essential pkg-config ;;
        arch) sudo pacman -S --needed --noconfirm base-devel pkgconf ;;
        fedora) sudo dnf install -y gcc make pkgconf-pkg-config ;;
        suse) sudo zypper --non-interactive install gcc make pkg-config ;;
    esac
    sh scripts/build-openparsec.sh release
fi

sudo sh scripts/install-openparsec.sh
systemctl --user daemon-reload
systemctl --user enable open-parsec-session.service
systemctl --user restart open-parsec-session.service
python3 scripts/setup-desktop.py

# Firewall hint (non-destructive)
if command -v ufw >/dev/null 2>&1 && sudo ufw status | grep -q "Status: active"; then
    printf '\n[INFO] UFW detected. To allow Parsec streaming, run:\n  sudo ufw allow 9000:9010/udp comment "Open Parsec"\n'
elif command -v firewall-cmd >/dev/null 2>&1 && sudo firewall-cmd --state >/dev/null 2>&1; then
    printf '\n[INFO] firewalld detected. To allow Parsec streaming, run:\n  sudo firewall-cmd --permanent --add-port=9000-9010/udp && sudo firewall-cmd --reload\n'
fi

printf '\nSign in to your Parsec account. Credentials are entered only in this terminal.\n'
sudo open-parsec-login --install
sudo systemctl enable --now open-parsecd.service

printf '\nSetup complete. Hosting starts at boot; the panel indicator starts at desktop login.\n'
printf 'For unattended desktop access, enable automatic login in your desktop settings.\n'
python3 /opt/open-parsec/apps/control/desktop_app.py --background >/dev/null 2>&1 &
