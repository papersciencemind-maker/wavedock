# Changelog

## 1.11.0 — 2027-01-01
- **A new color panel** for the accent and border colors, opening right under the button: ready-made colors, a field to drag in, a box for the color code (#rrggbb or #rgb), a button that copies it, and an eyedropper for any point on the screen.
- The colors used last are shared with MacMint Settings, GlassDeck and Lumi.

## 1.10.1 — 2026-12-31
- The dock is on the edge of the screen again, and centered, after the display scale was changed in System Settings (150% and back to 100%, for example). It used to stay where the old scale had it until it was restarted.

## 1.10.0 — 2026-12-30
- Liquid Glass: the liquid animation can be switched off; the glass is then a still pane and the icons just grow
- Liquid Glass can follow the look set in MacMint Settings, for all apps at once

## 1.9.2 — 2026-12-30
- **Liquid Glass looks like a drop of glass**: full round ends, the swell lies close round the icons, and the light falls from the top left instead of drawing an even white line round the dock (needs MacMint 1.130.3).
- With Liquid Glass the app name over an icon stands on glass too.
- The app name beside a dock on the left or right side is no longer cut off.

## 1.9.1 — 2026-12-30
- **Liquid Glass swells round the icons** that grow under the pointer, on every side of the screen, and follows it.
- With Liquid Glass the dock comes out on a spring: a touch past its place, then it settles.
- The glass and the icons now move in the same frame (needs MacMint 1.130.1).
- With automatic colors the glass is light or dark by what is behind it, not by the theme.

## 1.9.0 — 2026-12-30
- **New:** the Liquid Glass look: softly blurred glass whose edge bends what is behind, live, with nine settings. It needs MacMint 1.130 or later, which draws it; without it, or on a low battery, the dock is Solid.

## 1.8.4 — 2026-12-30
- **Changed:** the Solid look is fully opaque; it let 3% of what is behind through.

## 1.8.3 — 2026-12-29
- **Fixed:** clicking a web app (Google Keep, Drive…) could open a new window every time, because its window was taken for the browser's. This happened with apps installed by an older Chrome, whose launcher still names the window the old way, and with Web App Manager apps that share the browser's profile. ([#1](https://github.com/papersciencemind-maker/wavedock/issues/1))

## 1.8.2 — 2026-12-29
- **New:** the dock's menus and settings window in Tiếng Việt, 日本語, 中文 and 한국어. The language is the one chosen in MacMint, or the system's without MacMint.
- **Changed:** the three looks are called Clear, Frosted and Solid, as in the other apps of the family (they were True Transparent, Translucent and Matte). Your settings stay as they are.

## 1.8.1 — 2026-12-29
- **Changed:** with FrameDeck's screen frame on, the settings window hides what the frame decides by itself (background, colors, border, distance from the edge) and says so.

## 1.8.0 — 2026-12-29
- **New:** Monitor → “Every monitor” puts a dock on each screen.

## 1.7.8 — 2026-12-28
- **Changed:** in the Frame theme, FrameDeck casts one shadow round the frame and the dock together (the dock says where it is); with an older FrameDeck the dock still draws its own.

## 1.7.7 — 2026-12-28
- **Added:** in the Frame theme the dock casts the same shadow as the frame.

## 1.7.6 — 2026-12-28
- **Changed:** follows FrameDeck 0.2, whose frame no longer has a side bar.

## 1.7.5 — 2026-12-28
- **New:** with FrameDeck's screen frame on (MacMint's Frame theme) and the dock at the bottom, the dock is a tab that rises out of the frame, in the frame's colours and corner shape. It goes back to your own look when the frame is off.

## 1.7.4 — 2026-12-19
- **Fixed:** the Translucent blur could still keep a picture of a window that was caught half-way through closing or minimizing. While the dock is on screen, it now checks every moment whether the screen just above it still matches its picture. If not, it reads the screen again. It gives up for a while if something behind the dock keeps changing (a video, for example), so the dock doesn't keep blinking.

## 1.7.3 — 2026-12-19
- **Fixed:** the Translucent blur could show a dark, half-faded window when you minimized windows or jumped to the desktop quickly. The dock now waits for Cinnamon's window animation to finish, then reads the screen behind it again. It follows the effect speed set in Cinnamon.

## 1.7.2 — 2026-12-18
- **Fixed:** apps opened from the dock started in the folder the dock was started from. For example, a terminal opened in the WaveDock source folder after running `./install.sh`. The dock now always runs from your home folder.

## 1.7.1 — 2026-12-18
- **New:** border thickness, from 0.5 to 6 px.
- **Improved:** Settings only shows the options that apply. For example, blur appears only for Translucent, and the border color, opacity and thickness only while the border is on.

## 1.7.0 — 2026-12-18
- **New:** a border for True Transparent: an outline around the icons with no background, in *Settings → Appearance → Shape & border*. It has its own on/off switch (off by default), and uses the same color, opacity and corner shape as the other styles.

## 1.6.1 — 2026-12-18
- **Improved:** the helper that restarts the dock after a crash now uses about 12 MB of memory instead of about 47 MB. It lives in its own small file (`supervisor.py`) and no longer loads GTK.

## 1.6.0 — 2026-12-18
- **New:** blur for the Translucent background, with five strengths, in *Settings → Appearance → Style*. It is on by default. Cinnamon can't blur behind another program's window, so WaveDock takes a picture of what is behind the dock just before it appears, and shows that picture blurred (a smooth Gaussian blur of 6 to 48 pixels, with a little extra color, like frosted glass). Video or scrolling behind the dock does not move inside the blur until the dock appears again.

## 1.5.1 — 2026-12-18
- **Fixed:** the marks under running apps could be invisible with the Translucent background in light mode, because they were dark on a see-through background. They are now white with a dark outline whenever the background is mostly see-through, as in True Transparent. Separators got the same fix.

## 1.5.0 — 2026-12-18
- **New:** squircle corners for the dock's background and border, the new default. Switch back to *Rounded* in *Settings → Appearance → Shape & border*.

## 1.4.0 — 2026-12-18
- **New:** opacity slider for the Translucent background, in *Settings → Appearance → Style*, from fully clear to solid. The border keeps its own opacity.

## 1.3.0 — 2026-12-18
- **New:** border around the dock's background: on/off, color and opacity, in *Settings → Appearance*. By default the border uses your accent color. It applies to Translucent and Matte; True Transparent has no background to outline.
- **Fixed:** settings could change by themselves. Scrolling the Settings window with the pointer over a drop-down or slider changed its value. The wheel now only scrolls the page.
- **Fixed:** errors when every monitor disappears for a moment (suspend, cable change).
- **Fixed:** a dock started from *WaveDock Settings* now also restarts itself after a crash.

## 1.2.0 — 2026-12-11
- **New:** unread counts and progress bars on icons, for apps that publish them (Telegram, Discord and other Electron apps, Chromium downloads, …).
- **New:** attention alerts. An icon bounces and glows when its app needs you. Optionally, the hidden dock can also peek out.
- **New:** drag and drop. Drop files on an app's icon to open them with that app. Drop files on the Trash to delete them. Drop an application (`.desktop` file) onto the dock to pin it.
- **New (optional):** Trash, Show Desktop, separators and folder stacks (a grid of the newest files in a folder such as Downloads). Add them from right-click → *Add to Dock* or from *Settings → Dock Items*.
- **New (optional):** keyboard shortcuts. Super+1…9, or another modifier you choose, opens or switches to the dock's 1st–9th item. They are off until you enable them in *Settings → Shortcuts*. `wavedock --activate N` does the same from any custom shortcut.
- **New:** dock on the left or right screen edge, a choice of monitor, and a *hide when a window covers it* mode.
- **New:** colors follow Mint's light/dark setting, with an optional custom accent color.
- **New:** a once-a-day check for new versions (one plain request to GitHub; nothing about you is sent). It can be turned off in *Settings → About*.
- **New:** settings reorganized into tabs.
- **Fixed:** apps started from the dock no longer write their messages into the dock's log.
- Automatic tests now run on every change, on GitHub.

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
