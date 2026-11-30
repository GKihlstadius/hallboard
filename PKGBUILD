# Build and install on Arch / CachyOS from a clone of this repository:  makepkg -si
pkgname=hallboard
pkgver=0.1.0
pkgrel=1
pkgdesc="Settings for the Gamakay TK75 V5 magnetic keyboard: keys, magnetic switches, macro, lights, screen"
arch=('any')
url="https://github.com/GKihlstadius/hallboard"
license=('MIT')
depends=('python' 'pyside6' 'python-hidapi' 'python-pillow' 'python-numpy')
optdepends=('python-jeepney: screen light sync through KWin on KDE Plasma'
            'libpulse: parec, which music light sync reads the sound from'
            'pipewire-pulse: PulseAudio server on PipeWire, so parec can record what is playing'
            'grim: screen light sync on wlroots compositors'
            'spectacle: slow fallback for screen light sync')
makedepends=('python-build' 'python-installer' 'python-setuptools' 'python-wheel')
checkdepends=('python-pytest')
install=hallboard.install

build() {
  cd "$startdir"
  rm -rf dist build
  python -m build --wheel --no-isolation
}

check() {
  cd "$startdir"
  if [ ! -d backup ]; then
    echo "No backup/ folder in this checkout: the protocol tests need a keyboard dump, skipping them."
    QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_hallboard_app.py tests/test_keys.py tests/test_macros.py
    return
  fi
  QT_QPA_PLATFORM=offscreen python -m pytest -q tests
}

package() {
  cd "$startdir"
  python -m installer --destdir="$pkgdir" dist/*.whl
  install -Dm644 data/70-hallboard.rules "$pkgdir/usr/lib/udev/rules.d/70-hallboard.rules"
  install -Dm644 data/hallboard.desktop "$pkgdir/usr/share/applications/hallboard.desktop"
  install -Dm644 data/hallboard-tray.desktop "$pkgdir/usr/share/hallboard/hallboard-tray.desktop"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
