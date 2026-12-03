# Changelog

## 1.1.0 — 2026-12-03
- **Fixed:** the dock could crash at random, usually shortly after a window closed. It kept references to closed windows, which libwnck had already freed. It now tracks windows by their X id.
- **New:** window previews. Rest the pointer on an icon to see live thumbnails of that app's windows on the current workspace. Click to switch, × to close. Can be turned off, and the delay set, in Settings.
- **New:** automatic restart if the dock ever crashes, plus a log at `~/.cache/wavedock/wavedock.log`

## 1.0.0 — 2026-12-03
First release.
- Wave magnification using a continuous zoom field: the dock's edges stay still while the pointer moves across it
- True Transparent, Translucent and Matte themes; the background grows and shrinks with the zoom
- Icons drawn at the exact displayed size, matched to the same entries as the Cinnamon menu
- Strict per-workspace isolation; clicking an app that runs only on another workspace opens a new window on this one
- Always-hide overlay revealed only at the bottom screen edge
- Context menu, drag to reorder and unpin, scroll to cycle windows
- Live settings window, start at login, Plank launcher import
- `.deb` packaging and a per-user install script
