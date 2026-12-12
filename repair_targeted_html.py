from pathlib import Path
from datetime import datetime
import zipfile

base = Path("templates")
targets = ["earning.html", "profile.html"]

backup = Path(f"targeted_html_backup_{datetime.now():%Y%m%d_%H%M%S}.zip")

with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as z:
    for name in targets:
        z.write(base / name, arcname=f"templates/{name}")

print("Backup created:", backup)

# Earnings: repair lines 39-42.
path = base / "earning.html"
lines = path.read_text(encoding="utf-8").splitlines()

expected = [
    "Paid video purchases",
    "Premium memberships",
    "Eligible advertising revenue",
]

for index, phrase in zip([38, 39, 40], expected):
    if phrase not in lines[index]:
        raise RuntimeError(
            f"Unexpected earning.html line {index + 1}: {lines[index]}"
        )

lines[38] = "        <p>🔒 Paid video purchases</p>"
lines[39] = "        <p>💎 Premium memberships</p>"
lines[40] = "        <p>📺 Eligible advertising revenue</p>"
lines[41] = "        <p>💰 Other eligible creator rewards</p>"

path.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Repaired earning.html lines 39-42.")

# Profile: repair incomplete icon spans.
path = base / "profile.html"
lines = path.read_text(encoding="utf-8").splitlines()

if "legal-policy-icon" not in lines[1372]:
    raise RuntimeError("Unexpected profile.html line 1373")

if "legal-policy-icon" not in lines[1379]:
    raise RuntimeError("Unexpected profile.html line 1380")

lines[1372] = '            <span class="legal-policy-icon" aria-hidden="true">🤝</span>'
lines[1379] = '            <span class="legal-policy-icon" aria-hidden="true">🔐</span>'

path.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Repaired profile.html lines 1373 and 1380.")

print("Targeted repairs completed.")
