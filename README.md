<p align="center"><img src="docs/icon.png" width="112" alt="WaveDock icon"></p>

<h1 align="center">WaveDock</h1>

<p align="center">
A fluid, workspace-aware dock for <b>Linux Mint Cinnamon</b>.<br>
macOS-style wave magnification · Plank-like simplicity · strict per-workspace behaviour.
</p>

☕ Support my work: https://ko-fi.com/jimmakearts

<p align="center"><img src="docs/screenshot.png" alt="WaveDock in its Clear, Frosted and Solid looks"></p>

## Features

- **Wave magnification:** icons swell smoothly around the pointer, and the dock background grows and shrinks with them. Icons are drawn from the icon theme at the exact size shown, so they stay sharp at every zoom level.
- **Three looks:** *Clear* (icons float directly over your wallpaper), *Frosted* (see-through, blurred behind) and *Solid*.
- **Languages:** English, Tiếng Việt, 日本語, 中文 and 한국어. The dock uses the language chosen in MacMint, or the system's.
- **Same icons as the Mint menu:** windows are matched to the same `.desktop` entries the Cinnamon menu uses, so there are no "?" placeholders or mismatched icons.
- **Strict workspace isolation:** only apps on the current workspace show running dots, and unpinned apps from other workspaces don't appear.
- **Spawn, don't switch:** clicking an app that only runs on another workspace opens a **new window here**. It never pulls you to another workspace.
- **Window previews:** rest the pointer on an icon for half a second to see live thumbnails of that app's windows on this workspace. Click a thumbnail to switch to it, or click its × to close it.
- **Click to focus, click again to minimize.** Middle-click or Ctrl+click always opens a new window. Scrolling over an icon cycles that app's windows.
- **Always-hide overlay:** the dock takes no screen space, and appears only when the pointer touches the **very edge** of the screen. Video players and scrollbars near the edge won't trigger it. You can also have it hide only when a window covers it, or never hide.
- **Bottom, left or right edge**, on the monitor you choose.
- **Unread counts and progress bars** on icons, for apps that publish them (Telegram, Discord, Chromium downloads, …).
- **Attention alerts:** an icon bounces and glows when its app needs you.
- **Drag and drop:** drop files on an app to open them with it, or on the Trash to delete them. Drop an application onto the dock to pin it.
- **Optional extras:** Trash, Show Desktop, separators and **folder stacks** (the newest files in a folder like Downloads, one click away). Add only the ones you want.
- **Optional keyboard shortcuts:** Super+1…9 opens or switches to the dock's items. Off until you turn them on.
- **Light and dark:** follows Mint's color setting, with an optional custom accent color.
- **Update notice** when a new version comes out (can be turned off).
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
| Touch the screen edge the dock is on | Dock slides in |
| Click an app with no window on this workspace | Opens a new window **here** |
| Click an unfocused or minimized app | Brings it to the front |
| Click the focused app | Minimizes it |
| Middle-click / Ctrl+click | Always opens a new window |
| Rest the pointer on an icon | Window previews (click one to switch, × to close) |
| Scroll over an icon | Cycles that app's windows on this workspace |
| Drag a pinned icon sideways / up off the dock | Reorder / unpin |
| Right-click an icon | Windows, New Window, app actions, Pin/Unpin, Close, Dock Settings… |
| Drop files on an app / on the Trash | Open them with that app / move them to the trash |
| Drop an application (`.desktop` file) on the dock | Pin it there |
| Click a folder stack | Grid of its newest files (click one to open it) |
| Super+1…9 (if enabled) | Same as clicking the 1st…9th item |
| Right-click empty dock space | Add to Dock (Application, Trash, Show Desktop, Separator, Folder), Dock Settings…, Quit |

Command line:
```bash
wavedock              # start the dock
wavedock --settings   # open settings (starts the dock if needed)
wavedock --activate 3 # same as clicking the 3rd item (bind it to any key)
wavedock --quit       # stop the dock
wavedock --version
```

## Settings

Open them from the right-click menu → **Dock Settings…**:

- **Behavior:** hide mode (always / when a window covers it / never), delays, screen edge, monitor, window previews, attention alerts, start at login
- **Appearance:** background style, its opacity, blur and its strength, light/dark, accent color, corner shape (squircle or rounded), border (on/off, color, opacity), badges, labels, icon size, spacing, zoom
- **Dock Items:** add, remove and reorder apps, Trash, Show Desktop, separators and folder stacks
- **Shortcuts:** turn on Super+1…9 and pick the key combination (needs `gir1.2-keybinder-3.0`, installed with the .deb)
- **About:** version, update notice, log location

Settings are stored in `~/.config/wavedock/config.json`.

## Troubleshooting

If the dock ever crashes, it restarts itself within a second. Crashes and warnings are written to `~/.cache/wavedock/wavedock.log`. Please attach that file when you [report a bug](../../issues).

## Notes and limitations

- **Single-instance apps** (Thunderbird, for example) can't open a second window. When you click one on a workspace where it isn't running, WaveDock moves its existing window to your current workspace instead of switching you away.
- **Blur (Frosted)**: Cinnamon's compositor can't blur behind another program's window, so WaveDock blurs a picture of what was behind the dock when it appeared. Moving content behind it (video, scrolling) updates the next time the dock appears.
- **Wayland** isn't supported, because window tracking relies on X11 (libwnck).
- When the dock is set to always show, it floats over windows and doesn't reserve screen space.

## Running the tests

```bash
sudo apt install xvfb metacity dbus-x11
tests/run_tests.sh          # runs every test in a virtual screen
```

## Building the .deb

```bash
./packaging/build-deb.sh     # -> dist/wavedock_<version>_all.deb
```

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
