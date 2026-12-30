import os
import json
import subprocess

print("=== VERIFYING PHASE A CHROME EXTENSION ===")

extension_dir = "extension"
required_files = [
    "manifest.json",
    "background.js",
    "styles/badges.css",
    "content/youtube.js",
    "content/reddit.js",
    "content/twitter.js",
    "content/instagram.js",
    "popup/popup.html",
    "popup/popup.css",
    "popup/popup.js",
    "options/options.html",
    "options/options.css",
    "options/options.js",
    "icons/icon16.png",
    "icons/icon48.png",
    "icons/icon128.png"
]

missing = []
for rel_path in required_files:
    full_path = os.path.join(extension_dir, rel_path)
    if os.path.exists(full_path):
        print(f"[OK] {rel_path} ({os.path.getsize(full_path)} bytes)")
    else:
        print(f"[MISSING] {rel_path}")
        missing.append(rel_path)

if missing:
    print(f"\nVerification FAILED: {len(missing)} missing files.")
    exit(1)

# Validate manifest.json
try:
    with open(os.path.join(extension_dir, "manifest.json"), "r") as f:
        manifest = json.load(f)
    assert manifest.get("manifest_version") == 3, "Manifest version must be 3"
    print("\n[OK] Manifest V3 JSON is valid.")
except Exception as e:
    print(f"\n[ERROR] Manifest JSON invalid: {e}")
    exit(1)

print("\n=== PHASE A VERIFICATION SUCCESSFUL ===")
