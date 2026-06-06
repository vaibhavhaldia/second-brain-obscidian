#!/usr/bin/env python3
"""
Install AI History Sync as a native macOS app in /Applications.
Searchable via Spotlight after install.

Usage:
    python install_mac_app.py
    python install_mac_app.py --uninstall
"""

import os
import sys
import shutil
import subprocess
from pathlib import Path

APP_NAME = "AI History Sync"
APP_PATH = Path(f"/Applications/{APP_NAME}.app")
BUNDLE_ID = "com.vaibhav.aihistorysync"

REPO_DIR = Path(__file__).parent.resolve()
PYTHON = sys.executable
UVICORN = shutil.which("uvicorn") or str(Path(sys.executable).parent / "uvicorn")


def install():
    print(f"Installing {APP_NAME}...")

    contents = APP_PATH / "Contents"
    macos = contents / "MacOS"
    resources = contents / "Resources"
    macos.mkdir(parents=True, exist_ok=True)
    resources.mkdir(parents=True, exist_ok=True)

    # Info.plist
    (contents / "Info.plist").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>{APP_NAME}</string>
    <key>CFBundleDisplayName</key><string>{APP_NAME}</string>
    <key>CFBundleIdentifier</key><string>{BUNDLE_ID}</string>
    <key>CFBundleVersion</key><string>1.0</string>
    <key>CFBundleShortVersionString</key><string>1.0</string>
    <key>CFBundleExecutable</key><string>{APP_NAME}</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>LSMinimumSystemVersion</key><string>12.0</string>
    <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>""")

    # Launcher shell script
    launcher = macos / APP_NAME
    launcher.write_text(f"""#!/bin/bash
APP_DIR="{REPO_DIR}"
PORT=7842
UVICORN="{UVICORN}"
LOGFILE="/tmp/ai-history-sync.log"

if lsof -ti :$PORT > /dev/null 2>&1; then
    open "http://localhost:$PORT"
    exit 0
fi

cd "$APP_DIR"
nohup "$UVICORN" app:app --port $PORT --host 127.0.0.1 > "$LOGFILE" 2>&1 &

for i in $(seq 1 20); do
    curl -s "http://localhost:$PORT/api/stats" > /dev/null 2>&1 && break
    sleep 0.5
done

open "http://localhost:$PORT"
osascript -e 'display notification "Server running at localhost:7842" with title "AI History Sync" subtitle "Ready to sync"'
""")
    launcher.chmod(0o755)

    # Icon (violet circle with brain emoji)
    _write_icon(resources / "AppIcon.icns")

    # Register with Launch Services
    subprocess.run([
        "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister",
        "-f", str(APP_PATH)
    ], capture_output=True)

    print(f"✓ Installed to {APP_PATH}")
    print("  Open Spotlight (Cmd+Space) and search 'AI History Sync'")


def uninstall():
    if APP_PATH.exists():
        shutil.rmtree(APP_PATH)
        print(f"✓ Removed {APP_PATH}")
    else:
        print("App not found in /Applications")


def _write_icon(dest: Path):
    try:
        from PIL import Image, ImageDraw, ImageFont
        import tempfile, subprocess as sp

        img = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.ellipse([20, 20, 492, 492], fill=(124, 58, 237, 255))
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Apple Color Emoji.ttc", 300)
            draw.text((256, 256), "🧠", font=font, anchor="mm")
        except Exception:
            pass

        iconset = Path(tempfile.mkdtemp()) / "icon.iconset"
        iconset.mkdir()
        for size in [16, 32, 64, 128, 256, 512]:
            img.resize((size, size), Image.LANCZOS).save(iconset / f"icon_{size}x{size}.png")
        for size in [16, 32, 64, 128, 256]:
            img.resize((size * 2, size * 2), Image.LANCZOS).save(iconset / f"icon_{size}x{size}@2x.png")
        sp.run(["iconutil", "-c", "icns", str(iconset), "-o", str(dest)], capture_output=True)
    except Exception:
        pass  # Icon is optional — app works without it


if __name__ == "__main__":
    if "--uninstall" in sys.argv:
        uninstall()
    else:
        install()
