from pathlib import Path
from datetime import datetime
import zipfile

root = Path("templates")

repairs = {
    "community_guidelines.html": {
        '<div class="legal-icon" aria-hidden="true">ðŸ¤':
            '<div class="legal-icon" aria-hidden="true">🤝</div>',
    },
    "privacy_policy.html": {
        'ðŸ”’': '🔒',
        'ðŸ‘‹': '👋',
        'ðŸª': '🍪',
        'â˜ï¸': '⚙️',
    },
    "terms_conditions.html": {
        'ðŸ§‘”ðŸ’»': '🧑‍💻',
        'âš ï¸': '⚠️',
    },
    "homepage.html": {
        'âœ§': '✧',
        'â–£': '▣',
    },
    "meu_tube_premium.html": {
        'ðŸ‘‘': '🏆',
        'ðŸ’Ž': '💎',
        'ðŸ”’': '🔒',
    },
    "payment.html": {
        'ðŸ’³': '💳',
    },
    "premium.html": {
        '<h2>â Meu Tube Premium</h2>':
            '<h2>🏆 Meu Tube Premium</h2>',
    },
    "profile.html": {
        '<span class="legal-policy-icon" aria-hidden="true">Ã°Å¸Â¤Â':
            '<span class="legal-policy-icon" aria-hidden="true">🤝</span>',
        'ðŸ‘¤': '👤',
        'â¬‡ï¸': '⬇️',
        'â¬‡': '⬇️',
        'â–£': '▣',
        'â“˜': 'ℹ️',
        'â‡¥': '⇥',
        'ðŸ’°': '💰',
        'â˜ï¸': '⚙️',
    },
    "setting.html": {
        'ðŸ‘¤': '👤',
        'ðŸ”’': '🔒',
        'ðŸŽ¨': '🎨',
        'ðŸ””': '🔔',
        'ðŸ›¡ï¸': '🛡️',
        'âœ¨': '✨',
        'â„¹ï¸': 'ℹ️',
    },
    "wallet.html": {
        'ðŸ‘‘': '🏆',
        'ðŸ’°': '💰',
    },
    "withdrawl.html": {
        'ðŸ¦': '💸',
    },
}

# Validate files before changing anything.
for filename in repairs:
    path = root / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing template: {path}")

backup = Path(
    f"templates_icons_backup_{datetime.now():%Y%m%d_%H%M%S}.zip"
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

    if content != original:
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"Updated: {path}")
    else:
        print(f"No matching text found: {path}")

print("\nTargeted icon repair finished.")
