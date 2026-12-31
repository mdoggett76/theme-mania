"""Browser theme for Google Chrome in the active theme's colours (the same Chromium theme format as Edge).

  python -I engine/chrome_theme.py  ->  build/<theme>/chrome_theme/

Chrome no longer takes an unpacked theme from the command line (--load-extension is ignored by Google Chrome 137
and later), so it is loaded by hand once: chrome://extensions > Developer mode > Load unpacked > this folder.
Only colour keys Chrome really reads are written (chrome/browser/themes/browser_theme_pack.cc, kOverwritableColorTable).
The frame picture and New Tab picture are the ones the Edge theme uses; without a backdrop still yet, the New Tab
page is a plain dark colour.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import (TITLE_BG, TITLE_BG_INACTIVE, BG_0, BG_1, BG_3, GREEN, GREEN_HI, TEXT_2, TITLE_TEXT,  # noqa: E402
                     TITLE_TEXT_INACTIVE, UI_TEXT, EDGE_BUTTON_TINT, contrast)
import theme  # noqa: E402
import app_colors as A  # noqa: E402
import edge_theme as E  # noqa: E402  (frame, New Tab picture and icon are drawn the same way)

OUT = theme.build("chrome_theme")


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "images"))
    E.frame(True).save(os.path.join(OUT, "images", "frame.png"), optimize=True)
    E.frame(False).save(os.path.join(OUT, "images", "frame_inactive.png"), optimize=True)
    E.icon().save(os.path.join(OUT, "images", "icon.png"))
    images = {"theme_frame": "images/frame.png", "theme_frame_inactive": "images/frame_inactive.png"}
    if os.path.isfile(theme.still()):
        E.ntp_background().save(os.path.join(OUT, "images", "ntp_background.jpg"), quality=90)
        images["theme_ntp_background"] = "images/ntp_background.jpg"
    else:
        print("WARNING: no backdrop still yet - the New Tab page is a plain colour until the backdrop is built")
    c = lambda v: list(v[:3])  # noqa: E731
    dim = A.lift(TEXT_2, TITLE_BG_INACTIVE, 4.5)
    manifest = {
        "manifest_version": 3,
        "name": theme.NAME,
        "version": "1.0",
        "description": theme.T.DESCRIPTION.replace("WindowBlinds skin", "desktop theme"),
        "icons": {"128": "images/icon.png"},
        "theme": {
            "images": images,
            "colors": {
                "frame": c(TITLE_BG), "frame_inactive": c(TITLE_BG_INACTIVE),
                "frame_incognito": c(BG_0), "frame_incognito_inactive": c(BG_0),
                "background_tab": c(TITLE_BG), "background_tab_inactive": c(TITLE_BG_INACTIVE),
                "background_tab_incognito": c(BG_0), "background_tab_incognito_inactive": c(BG_0),
                "toolbar": c(BG_1),
                "tab_text": c(TITLE_TEXT),
                "tab_background_text": c(A.lift(TITLE_TEXT_INACTIVE, TITLE_BG, 4.5)),
                "tab_background_text_inactive": c(dim),
                "tab_background_text_incognito": c(A.lift(TITLE_TEXT_INACTIVE, BG_0, 4.5)),
                "tab_background_text_incognito_inactive": c(A.lift(TEXT_2, BG_0, 4.5)),
                "bookmark_text": c(UI_TEXT),
                "toolbar_text": c(UI_TEXT),
                "toolbar_button_icon": c(A.lift(GREEN_HI, BG_1, 4.5)),
                "omnibox_background": c(BG_0),
                "omnibox_text": c(UI_TEXT),
                "button_background": c(BG_3),
                "ntp_background": c(BG_0),
                "ntp_text": c(UI_TEXT),
                "ntp_link": c(A.LINK),
                "ntp_header": c(GREEN),
            },
            "tints": {"buttons": EDGE_BUTTON_TINT},
            "properties": {"ntp_background_alignment": "center", "ntp_background_repeat": "no-repeat"},
        },
    }
    json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8"), indent=2)
    col = manifest["theme"]["colors"]
    for name, fg, bg in (("tab text on the toolbar", "tab_text", "toolbar"), ("toolbar text", "toolbar_text", "toolbar"),
                         ("address bar text", "omnibox_text", "omnibox_background"),
                         ("other tabs' text on the frame", "tab_background_text", "frame"),
                         ("New Tab text", "ntp_text", "ntp_background")):
        r = contrast(col[fg], col[bg])
        if r < 4.5:
            print(f"WARNING: Chrome {name} is only {r:.1f}:1")
    print("Chrome theme at", OUT)


if __name__ == "__main__":
    main()
