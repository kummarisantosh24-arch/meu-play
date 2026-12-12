from pathlib import Path
from datetime import datetime
import zipfile

base = Path("templates")

repairs = {
    "premium.html": {
        "Ã¢Â Meu Tube Premium": "🏆 Meu Tube Premium",
    },
    "privacy_policy.html": {
        "ðŸª": "🍪",
        "â˜ï¸": "⚙️",
    },
    "profile.html": {
        "Ã¢ËœÂÃ¯Â¸Â Open Google Drive": "☁️ Open Google Drive",
    },
    "terms_conditions.html": {
        "ðŸ§‘”ðŸ’»": "🧑‍💻",
        "âš ï¸": "⚠️",
    },
    "withdrawl.html": {
        "Withdrawals Ã°Å¸ÂÂ¦": "Withdrawals 💸",
    },
}

# Back up all files before editing
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = Path(f"active_templates_repair_backup_{timestamp}.zip")

with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as archive:
    for filename in repairs:
        path = base / filename
        if path.exists():
            archive.write(path, arcname=filename)

print(f"Backup created: {backup}")

# Apply exact replacements
for filename, replacements in repairs.items():
    path = base / filename

    if not path.exists():
        print(f"SKIPPED: {filename} not found")
        continue

    content = path.read_text(encoding="utf-8")
    original = content
    file_ok = True

    for old, new in replacements.items():
        count = content.count(old)

        if count != 1:
            print(f"CHECK REQUIRED: {filename}: expected 1 match, found {count}")
            file_ok = False
            continue

        content = content.replace(old, new, 1)
        print(f"REPAIRED: {filename}: {old} -> {new}")

    if file_ok:
        path.write_text(content, encoding="utf-8")
        print(f"Saved: {filename}")
    else:
        print(f"NOT SAVED: {filename} (please inspect unmatched text)")

print("\nRepair script finished.")
