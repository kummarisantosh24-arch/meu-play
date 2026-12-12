from pathlib import Path
from datetime import datetime
import zipfile

base = Path("templates")

repairs = {
    "homepage.html": {
        "â™©": "🎙",
        "âŒ‚": "▦",
        "â–¤": "▤",
        "â—‰": "◉",
        "â™™": "♟",
        "â—–": "◖",
        "â—‡": "◇",
        "âœ¦": "✦",
        "â—·": "▶",
        "â™¡": "♡",
        "â‡©": "⇩",
        "âŒ": "▣",
    },
    "premium.html": {
        "â Meu Tube Premium": "🏆 Meu Tube Premium",
    },
    "privacy_policy.html": {
        "ðŸª": "🍪",
        "â˜ï¸": "⚙️",
    },
    "profile.html": {
        "â˜ï¸ Open Google Drive": "☁️ Open Google Drive",
        "ðŸ“œ": "📜",
    },
    "setting.html": {
        "⚙ï¸": "⚙️",
    },
    "terms_conditions.html": {
        "ðŸ§‘”ðŸ’»": "🧑‍💻",
        "âš ï¸": "⚠️",
    },
    "withdrawl.html": {
        "ðŸ¦": "💸",
    },
}

for name in repairs:
    if not (base / name).is_file():
        raise FileNotFoundError(base / name)

backup = Path(f"active_templates_backup_{datetime.now():%Y%m%d_%H%M%S}.zip")

with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as z:
    for name in repairs:
        z.write(base / name, arcname=f"templates/{name}")

print("Backup created:", backup)

for name, mapping in repairs.items():
    path = base / name
    content = path.read_text(encoding="utf-8")
    original = content

    for old, new in mapping.items():
        content = content.replace(old, new)

    if content != original:
        path.write_text(content, encoding="utf-8", newline="\n")
        print("Updated:", name)
    else:
        print("No matching text:", name)

print("Active template repair completed.")
