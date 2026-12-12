from pathlib import Path
from datetime import datetime
import zipfile

root = Path("templates")

repairs = {
    "creator_studio.html": {
        "Ã¢Å’â€š": "▦",
        "Ã¢â€“Â¤": "▤",
        "Ã¢â€“Â§": "▧",
        "Ã¢â€“Â£": "▣",
        "Ã¢Å“Â¦": "✦",
        "Ã¢Å“Â§": "✧",
        "Ã¢â€“Â¯": "▰",
        "Ã¢â€”Ë†": "◇",
        "Ã¯Â¼Â´": "T",
        "Ã¢ËœÂ¼": "☼",
        "Ãƒâ€”": "×",
        "Ã¢â€¡â€¹": "⇋",
        "Ã¢Å“â€š": "✂",
        "Ã¯Â¼â€¹": "＋",
        "Ã¢â€“Â·": "▶",
        "Ã¢â€“Â§": "▧",
        "Ã¢â€“Â£": "▣",
        "Ãƒâ€”": "×",
        "Ã¢â€”Â£": "▣",
        "â™«": "♫",
        "â–¶": "▶",
        "â€”": "—",
        "Â·": "·",
        "Â": "",
        "←»": "↻",
        "0.5Ãƒâ€”": "0.5×",
        "0.75Ãƒâ€”": "0.75×",
        "1Ãƒâ€”": "1×",
        "1.25Ãƒâ€”": "1.25×",
        "1.5Ãƒâ€”": "1.5×",
        "2Ãƒâ€”": "2×",
        '<a href="{{ url_for(\'home\') }}">â†':
            '<a href="{{ url_for(\'home\') }}">← Back to Meu Tube</a>',
    },
    "earning.html": {
        '<strong>Ã°Å¸â€˜â€˜ Meu Tube Earnings</strong>':
            '<strong>🏆 Meu Tube Earnings</strong>',
        '<h1>Creator Earnings Ã°Å¸â€œÅ </h1>':
            '<h1>Creator Earnings 📊</h1>',
        '<div class="amount">â‚¹{{ video_earnings }}</div>':
            '<div class="amount">₹{{ video_earnings }}</div>',
        '<div class="amount">â‚¹{{ premium_earnings }}</div>':
            '<div class="amount">₹{{ premium_earnings }}</div>',
        '<div class="amount">â‚¹{{ ad_earnings }}</div>':
            '<div class="amount">₹{{ ad_earnings }}</div>',
        '<p>Ã°Å¸â€':
            '<p>🔒 Paid video purchases</p>',
        '<p>Ã°Å¸â€™Å½ Premium memberships</p>':
            '<p>💎 Premium memberships</p>',
        '<p>Ã°Å¸â€œÂº Eligible advertising revenue</p>':
            '<p>📺 Eligible advertising revenue</p>',
        '<p>Ã°Å¸Â¤Â':
            '<p>Creator earnings depend on eligible platform features and applicable terms.</p>',
    },
    "profile.html": {
        'Ã¢ËœÂÃ¯Â¸Â Open Google Drive':
            '☁️ Open Google Drive',
        '<span class="legal-policy-icon" aria-hidden="true">Ã°Å¸Â¤Â':
            '<span class="legal-policy-icon" aria-hidden="true">🤝</span>',
    },
    "privacy_policy.html": {
        'ðŸª': '🍪',
        'â˜ï¸': '⚙️',
    },
    "terms_conditions.html": {
        '<div class="legal-icon" aria-hidden="true">ðŸ“œ</div>':
            '<div class="legal-icon" aria-hidden="true">📜</div>',
        'ðŸ§‘”ðŸ’»': '🧑‍💻',
        'âš ï¸': '⚠️',
    },
    "premium.html": {
        '<h2>â Meu Tube Premium</h2>':
            '<h2>🏆 Meu Tube Premium</h2>',
    },
    "withdrawl.html": {
        'ðŸ¦': '💸',
    },
}

# Validate all target files before making a backup.
for filename in repairs:
    if not (root / filename).is_file():
        raise FileNotFoundError(f"Missing file: {root / filename}")

backup = Path(
    f"templates_final_repair_backup_{datetime.now():%Y%m%d_%H%M%S}.zip"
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
        print(f"Updated: {filename}")
    else:
        print(f"No matching replacements: {filename}")

print("\nRepair script completed.")
