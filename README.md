# Hallboard

Hallboard is a Linux settings app for the **Gamakay TK75 V5** magnetic (Hall effect) keyboard. It does what
the vendor's Windows app does for everyday use: key remapping per profile and per Fn layer, magnetic switch
settings (actuation, rapid trigger, dead zones), DKS, mod-tap, toggle and snap keys, travel calibration, the
macro, the 128x128 screen, the lighting and saving the whole configuration to a file. It is written in Python
with Qt 6 (PySide6) and talks to the keyboard over hidraw, so it needs no driver and no root.

Swedish step by step guide: [GUIDE.md](GUIDE.md).

![Keyboard settings](docs/hb_keyboard_keys.png)

## Independent project

Hallboard is an independent, open source project. It is **not made by, endorsed by or affiliated with
Gamakay or Rongyuan** (the maker of the keyboard's controller and of the vendor app). The protocol was worked
out from the keyboard's own behaviour and from the vendor app's code for compatibility. No vendor artwork,
logo or code is included.

### Not included, on purpose

- **Firmware upgrades.** Flashing goes through a bootloader protocol where a broken or interrupted transfer
  can leave the keyboard unusable (bricked). The firmware files also only come from the vendor's server. Use
  the vendor app on Windows if you need a firmware update.
- **The vendor's cloud community and account** (shared light effects, macros and configurations, login).
  They need the vendor's servers and a vendor account. Hallboard saves configurations as local JSON files
  instead.

### Known firmware limitation: one macro

On the TK75 V5 (firmware V505) only **macro slot 0** keeps its data. Macros written to slots 1 to 49 are
accepted by the keyboard but are gone when read back. Hallboard therefore always writes the macro to slot 0,
reads it back to verify it, and says so on the macro page. Every key bound to a macro plays that one macro
(in repeat, toggle or while held mode). The code keeps the slot as a parameter, so other firmware can use
more slots later.

## Install (Arch, CachyOS, Manjaro)

```sh
sudo pacman -S --needed git base-devel
git clone https://github.com/GKihlstadius/hallboard
cd hallboard
makepkg -si
```

Then unplug the keyboard and plug it in again: the package installs a udev rule
(`/usr/lib/udev/rules.d/70-hallboard.rules`) that gives the logged in user access to the keyboard.

Other distributions: install PySide6, hidapi (Python), Pillow and NumPy, copy `data/70-hallboard.rules` to
`/etc/udev/rules.d/`, run `sudo udevadm control --reload` and `pip install .`.

## Use

```sh
hallboard                     # open the window
hallboard --tray              # start in the system tray (profile switching from the tray menu)
hallboard --fake              # a simulated keyboard, no USB access, for trying the app out
hallboard info                # firmware versions, profile, light, settings
hallboard backup FILE.json    # save the whole configuration
hallboard restore FILE.json   # write it back (--only keys,magnetism,fn,macro,light,settings,userpic)
hallboard profile 2           # switch onboard profile (1 to 3)
hallboard light wave '#ff8000'      # main light: mode and colour
hallboard light breath rainbow --brightness 3
```

## Pages

| Page | What it does |
|---|---|
| **Keyboard settings** | The keyboard drawing on top, a profile selector, Read device configuration and Travel calibration. Tabs: **Custom keys** (combinations of up to 3 keys, macro with repeat, toggle or while held, media and system functions, mouse buttons, disable, reset key), **Magnetic switches** (per key, selected keys or all keys: actuation, separate release point, rapid trigger with press and release sensitivity, bottom and top dead zone, switch type, live travel test), **Advanced keys** (DKS with 4 bindings and 4 stages, MT hold and tap with hold time, TGL long press or rapid fire, Snap pairs), **Other settings** (Windows or Mac mode, automatic OS detection, report rate, anti-mistouch, rapid trigger stability, WASD swap, sleep times) |
| **Fn layer** | What Fn plus a key does, separately for Windows and Mac, with the same picker. System keys are locked like in the vendor app |
| **Macro editor** | Record from the keyboard in the window, add, edit, move and delete key and mouse button events, delays, a fixed interval, repeat count; writes slot 0 and verifies it |
| **Display** | Load an image or GIF, crop (fit or fill with zoom and position), preview of the exact RGB565 result, write to static layer 1 to 5 or as an animation with progress, clear the screen (with confirmation), sync the clock, screen language, live system info (CPU, temperature, memory, disk, network) |
| **Lighting** | Main light (effect, colour, rainbow, brightness, speed, direction), per-key colour painter with five picture slots, per-key animation from a GIF, side light |
| **Light sync** | Music spectrum (through `parec`) or screen colours streamed to the keys. The TK75 V5 claims in its firmware answer that it has no light sync, and the vendor app hides the page for it, but the stream works: tested on the keyboard. Stopping restores your lighting |
| **Local configuration** | Save everything (all 3 profiles with key maps, DKS/MT/TGL bindings and magnetic switches, both Fn layers, macro, lights, per-key pictures, settings) to a JSON file, load it, choose parts and write them back, export a dated backup |
| **More** | Firmware versions, language (English or Swedish), light or dark theme, start at login (XDG autostart), tray icon, factory reset with a typed confirmation, about |

Every keyboard command runs in one background thread, so the window never freezes; long uploads show a
progress bar and errors appear in the status bar.

## Screen light sync on KDE Plasma

Screen sync uses KWin's screenshot interface, which KWin only offers to programs started from a desktop
entry that declares it. The installed `hallboard.desktop` does; start Hallboard from the menu. `grim`
(wlroots) and `spectacle` (slow) are used as fallbacks.

## Development

```sh
python -m pytest -q tests                                   # protocol, backend and GUI tests
QT_QPA_PLATFORM=offscreen python tools/gui_smoke.py shots/  # drive every page against the fake, save screenshots
python -m hallboard --fake                                  # the window with a simulated keyboard
```

The simulated keyboard (`hallboard/fake.py`) answers from a read-only dump in `backup/` when there is one,
otherwise from factory defaults, and applies every write in memory (including the one-macro limit).
Protocol notes are in `rea/specs/` when present in your checkout.

## License

MIT, see [LICENSE](LICENSE).
