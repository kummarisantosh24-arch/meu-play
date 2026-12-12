from pathlib import Path
from datetime import datetime
import zipfile

files = {
    "creator_studio.html": {
        "âŒ‚": "▦",
        "â–¤": "▤",
        "â–§": "▧",
        "â–£": "▣",
        "â–¯": "▰",
        "â–¦": "▦",
        "â–·": "▶",
        "âœ¦": "✦",
        "âœ§": "✧",
        "â—ˆ": "◇",
        "â˜¼": "☼",
        "Ã—": "×",
        "â‡‹": "⇋",
        "âœ‚": "✂",
        "ï¼‹": "＋",
    },
    "earning.html": {
        "ðŸ‘‘": "🏆",
        "ðŸ“Š": "📊",
        "ðŸ”’": "🔒",
        "ðŸ’Ž": "💎",
        "ðŸ“º": "📺",
    },
    "premium.html": {
        "<h2>â Meu Tube Premium</h2>":
            "<h2>🏆 Meu Tube Premium</h2>",
    },
    "privacy_policy.html": {
        "ðŸª": "🍪",
        "â˜ï¸": "⚙️",
    },
    "profile.html": {
        "â˜ï¸ Open Google Drive": "☁️ Open Google Drive",
    },
    "terms_conditions.html": {
        "ðŸ§‘”ðŸ’»": "🧑‍💻",
        "âš ï¸": "⚠️",
    },
    "withdrawl.html": {
        "ðŸ¦": "💸",
    },
}

base = Path("templates")

for name in files:
    if not (base / name).is_file():
        raise FileNotFoundError(base / name)

backup = Path(f"templates_exact_repair_{datetime.now():%Y%m%d_%H%M%S}.zip")

with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as z:
    for name in files:
        z.write(base / name, arcname=f"templates/{name}")

print("Backup:", backup)

for name, replacements in files.items():
    path = base / name
    content = path.read_text(encoding="utf-8")
    original = content

    for old, new in replacements.items():
        content = content.replace(old, new)

    if content != original:
        path.write_text(content, encoding="utf-8", newline="\n")
        print("Repaired:", name)
    else:
        print("No matching text:", name)

print("Safe character repairs completed.")
