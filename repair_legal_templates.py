from pathlib import Path
from datetime import datetime
import zipfile

root = Path("templates")

repairs = {
    "accept_terms.html": {
        '<div class="legal-icon" aria-hidden="true">ðŸ“':
        '<div class="legal-icon" aria-hidden="true">📋</div>',
    },
    "community_guidelines.html": {
        'ðŸ’¬': '💬',
        'ðŸ›¡ï¸': '🛡️',
        'ðŸªª': '👤',
        '©ï¸': '©️',
        'ðŸš©': '🚩',
        '⚖ï¸': '⚖️',
        'ðŸ“˜': '📘',
    },
    "privacy_policy.html": {
        'ðŸ”Ž': '🔎',
        'ðŸª': '🍪',
        'ðŸ—„ï¸': '🗄️',
        'ðŸŽ¯': '🎯',
        'ðŸ›¡ï¸': '🛡️',
        'â˜ï¸': '⚙️',
        'ðŸ“¤': '📤',
        'ðŸ§': '🧑',
        'ðŸ§’': '🧒',
        'ðŸ”„': '🔄',
        'âœ‰ï¸': '✉️',
    },
    "terms_conditions.html": {
        '<h2><span aria-hidden="true">ðŸ”':
        '<h2><span aria-hidden="true">🔐</span> Account security</h2>',
        '©ï¸': '©️',
        '⚖ï¸': '⚖️',
        'âœ…': '✅',
        'ðŸ§‘”ðŸ’»': '🧑‍💻',
        'ðŸŽ¥': '🎥',
        'ðŸ’¬': '💬',
        'ðŸš«': '🚫',
        'â¬‡ï¸': '⬇️',
        'ðŸ§°': '🧰',
        'âš ï¸': '⚠️',
        'ðŸ”„': '🔄',
        'âœ‰ï¸': '✉️',
    },
    "homepage.html": {
        'We”™ll': 'We’ll',
    },
}

# Check that all files exist before creating the backup.
for filename in repairs:
    path = root / filename
    if not path.is_file():
        raise FileNotFoundError(f"Required template not found: {path}")

backup = Path(
    f"templates_legal_repair_backup_{datetime.now():%Y%m%d_%H%M%S}.zip"
)

with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as archive:
    for filename in repairs:
        archive.write(root / filename, arcname=f"templates/{filename}")

print(f"Backup created: {backup}")

for filename, replacements in repairs.items():
    path = root / filename
    content = path.read_text(encoding="utf-8")
    original = content

    for old, new in replacements.items():
        content = content.replace(old, new)

    path.write_text(content, encoding="utf-8", newline="\n")

    if content != original:
        print(f"Repaired: {path}")
    else:
        print(f"No matching text changed: {path}")

print("\nTargeted template repairs completed.")
