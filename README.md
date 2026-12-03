<p align="center"><img src="docs/icon.png" width="112" alt="WaveDock icon"></p>

<h1 align="center">WaveDock</h1>

<p align="center">
A fluid, workspace-aware dock for <b>Linux Mint Cinnamon</b>.<br>
macOS-style wave magnification · Plank-like simplicity · strict per-workspace behaviour.
</p>

<p align="center"><img src="docs/screenshot.png" alt="WaveDock in True Transparent, Translucent and Matte themes"></p>

## Features

- **Wave magnification:** icons swell smoothly around the pointer, and the dock background grows and shrinks with them. Icons are drawn from the icon theme at the exact size shown, so they stay sharp at every zoom level.
- **Three looks:** *True Transparent* (icons float directly over your wallpaper), *Translucent* and *Matte*.
- **Same icons as the Mint menu:** windows are matched to the same `.desktop` entries the Cinnamon menu uses, so there are no "?" placeholders or mismatched icons.
- **Strict workspace isolation:** only apps on the current workspace show running dots, and unpinned apps from other workspaces don't appear.
- **Spawn, don't switch:** clicking an app that only runs on another workspace opens a **new window here**. It never pulls you to another workspace.
- **Window previews:** rest the pointer on an icon for half a second to see live thumbnails of that app's windows on this workspace. Click a thumbnail to switch to it, or click its × to close it.
- **Click to focus, click again to minimize.** Middle-click or Ctrl+click always opens a new window. Scrolling over an icon cycles that app's windows.
- **Always-hide overlay:** the dock takes no screen space, and appears only when the pointer touches the **very bottom edge** of the screen. Video players and scrollbars near the bottom won't trigger it.
- **Stable order:** pinned apps stay where you put them, and running apps are added in the order they were opened. Icons never jump around.
- **Context menu:** window list, New Window, the app's own actions, Pin/Unpin, Close and Dock Settings.
- **Live settings window:** every change applies instantly, with no config files to edit and no restart.
- **Drag to arrange:** drag pinned icons sideways to reorder them, or drag one up off the dock to unpin it.
- **Imports your Plank launchers** on first run.

## Requirements

- Linux Mint 21/22 with **Cinnamon on X11** (the default session). Other X11 desktops may work.
- Python 3 with GTK 3 and libwnck. These are already installed on Linux Mint. Elsewhere:
  `sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-wnck-3.0`

## Install

### Option A: .deb package
Download `wavedock_<version>_all.deb` from the [Releases](../../releases) page, double-click it, then start **WaveDock Settings** from the menu (or run `wavedock`). On first launch, WaveDock adds itself to your login startup. You can turn that off in its settings.

### Option B: from source (no sudo)
```bash
git clone https://github.com/papersciencemind-maker/wavedock.git
cd wavedock
./install.sh                  # or: ./install.sh --replace-plank   (also stops Plank)
```

### Uninstall
```bash
./uninstall.sh            # source install (add --purge to delete settings too)
sudo apt remove wavedock  # .deb install
```

## Usage

| Action | Result |
|---|---|
| Touch the bottom screen edge | Dock slides in |
| Click an app with no window on this workspace | Opens a new window **here** |
| Click an unfocused or minimized app | Brings it to the front |
| Click the focused app | Minimizes it |
| Middle-click / Ctrl+click | Always opens a new window |
| Rest the pointer on an icon | Window previews (click one to switch, × to close) |
| Scroll over an icon | Cycles that app's windows on this workspace |
| Drag a pinned icon sideways / up off the dock | Reorder / unpin |
| Right-click an icon | Windows, New Window, app actions, Pin/Unpin, Close, Dock Settings… |
| Right-click empty dock space | Dock Settings…, Quit |

Command line:
```bash
wavedock              # start the dock
wavedock --settings   # open settings (starts the dock if needed)
wavedock --quit       # stop the dock
wavedock --version
```

## Settings

Open them from the right-click menu → **Dock Settings…**:

- Always-hide on/off, hide delay, reveal delay, start at login, window previews and their delay
- Theme, icon size, icon spacing, magnification on/off, zoom intensity, zoom width, app-name labels, distance from the screen edge
- Pinned applications: add, remove, reorder

Settings are stored in `~/.config/wavedock/config.json`.

## Troubleshooting

If the dock ever crashes, it restarts itself within a second. Crashes and warnings are written to `~/.cache/wavedock/wavedock.log`. Please attach that file when you [report a bug](../../issues).

## Notes and limitations

- **Single-instance apps** (Thunderbird, for example) can't open a second window. When you click one on a workspace where it isn't running, WaveDock moves its existing window to your current workspace instead of switching you away.
- **Translucent** is a frosted *look*: Cinnamon's compositor can't blur what's behind an X11 dock.
- **Wayland** isn't supported, because window tracking relies on X11 (libwnck).
- When the dock is set to always show, it floats over windows and doesn't reserve screen space.

## Building the .deb

```bash
./packaging/build-deb.sh     # -> dist/wavedock_<version>_all.deb
```

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
