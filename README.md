# Mark and Copy

A browser extension for Chromium and Firefox on Linux. Select part of the screen, mark it with a highlighter or bingo circles, and copy the picture to the clipboard.

The toolbar button opens the menu. Highlighter or Bingo starts a screen selection: click one corner, then the other corner. The picture opens in its own window. Press Esc or close that window to copy the picture.

## How the screen is copied

The browser cannot photograph the whole screen, so a small helper program does it: `host/capture.py`, started by the browser through native messaging.

- **Wayland** (Hyprland, sway, Omarchy): the helper takes the screen with `grim` first, then shows that frozen picture full screen. A plate at the top says "Click one corner. Esc stops." The copy is cut from the frozen picture, so the plate and the marquee are never in it. When the picture window is closed without Esc, the helper puts the picture on the clipboard with `wl-copy`.
- **X11**: the helper opens a see-through window over the live screen and copies the rectangle from the screen after the second click.

## Requirements

- Linux.
- Python 3 with PyGObject, pycairo, and GTK 3 (Arch: `python-gobject`, `python-cairo`, `gtk3`).
- Wayland: `grim` and `wl-clipboard`. The compositor must offer screencopy (Hyprland and sway do).
- X11: a compositing window manager, or the selection window is not see-through.
- Chromium 148 or later, or Firefox 128 or later. Chromium 148 is the first with the `browser` namespace the scripts use (Chrome docs, checked 2026-12-16). In Firefox the extension is unsigned, so it needs Firefox ESR, Developer Edition, or Nightly with `xpinstall.signatures.required` set to false.

## Install in Chromium

1. Register the helper. This file lives outside the repo, because it holds the path to your copy:

   ```sh
   mkdir -p ~/.config/chromium/NativeMessagingHosts
   sed "s|@CAPTURE_PY@|$PWD/host/capture.py|" host/mark_and_copy.chromium.json.in \
     > ~/.config/chromium/NativeMessagingHosts/mark_and_copy.json
   chmod +x host/capture.py
   ```

2. Load the extension. Either:
   - add this folder to the `--load-extension=` line in `~/.config/chromium-flags.conf` (Omarchy loads its own extensions the same way), then quit and start Chromium; or
   - open `chrome://extensions`, turn on Developer mode, click Load unpacked, and pick this folder.

The manifest has a `key`, so the extension ID is always `mkgggahfboamgbmikgejnbehopdmcpbj`. The helper registration allows only that ID. The private key was not kept: the extension is loaded unpacked, never packed.

## Install in Firefox

1. Register the helper:

   ```sh
   mkdir -p ~/.mozilla/native-messaging-hosts
   sed "s|@CAPTURE_PY@|$PWD/host/capture.py|" host/mark_and_copy.json.in \
     > ~/.mozilla/native-messaging-hosts/mark_and_copy.json
   chmod +x host/capture.py
   ```

2. Build the extension file and install it from `about:addons` (Install Add-on From File):

   ```sh
   zip -r mark-and-copy.xpi manifest.json *.html *.css *.js icons
   ```

Firefox loads a replaced extension file only after a full quit and restart.

## Tests

```sh
python3 -m unittest discover -s tests -t .
```

They cover the rectangle math and the message framing in `host/geometry.py` and `host/messages.py`. They need no screen.

The windows, the clicks, and the clipboard have no automated test. Check them by hand:

1. Click the Mark and Copy button. The menu shows Highlighter and Bingo, and no Place score.
2. Click Highlighter. The screen freezes, and the plate says "Click one corner. Esc stops."
3. Click one corner. The plate says "Click the other corner. Esc stops." A dashed box follows the pointer.
4. Click the other corner. A window opens with only that part of the screen.
5. Click two corners over a line of text. The line turns yellow-green.
6. Press Esc. The window closes. Paste into another program: the marked picture is there.
7. Do steps 1 to 5 again, then close the window with its close button or the window manager instead of Esc. Paste: the marked picture is there.

## Limits

- No undo for bingo circles. A highlight box over a highlight takes it off.
- While a picture is open, Highlighter and Bingo change the tool on that picture. To take a new picture, press Esc first.
- On Wayland the copy comes from the screen as it was at the click on Highlighter or Bingo. Anything that changes after that is not in it.

## License

MIT. See LICENSE.
