from pathlib import Path
from datetime import datetime
import zipfile
import re

repairs = {
    "premium.html": [
        ("Meu Tube Premium</h2>", "❤️ Meu Tube Premium</h2>"),
    ],
    "privacy_policy.html": [
        ("Cookies and session information</h2>", "🍪"),
        ("Third-party services and integrations</h2>", "⚙️"),
    ],
    "profile.html": [
        ("Open Google Drive", "☁️ Open Google Drive"),
    ],
    "terms_conditions.html": [
        ("Eligibility</h2>", "🧑‍💻"),
        ("Limitation of liability</h2>", "⚠️"),
    ],
    "withdrawl.html": [
        ("Withdrawals", "Withdrawals 🏦"),
    ],
}

folder = Path("templates")
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = Path(f"exact_unicode_backup_{timestamp}.zip")

with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as archive:
    for filename in repairs:
        archive.write(folder / filename, arcname=filename)

print(f"Backup created: {backup}")

for filename, tasks in repairs.items():
    path = folder / filename
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = 0

    for index, original in enumerate(lines):
        line = original.rstrip("\r\n")
        ending = original[len(line):]

        if filename == "premium.html" and "Meu Tube Premium</h2>" in line:
            line = re.sub(
                r"<h2>.*Meu Tube Premium</h2>",
                "<h2>❤️ Meu Tube Premium</h2>",
                line
            )
            changed += 1

        elif filename == "privacy_policy.html":
            if "Cookies and session information</h2>" in line:
                line = re.sub(
                    r'(<span aria-hidden="true">).*?(</span>)',
                    r'\1🍪\2',
                    line
                )
                changed += 1
            elif "Third-party services and integrations</h2>" in line:
                line = re.sub(
                    r'(<span aria-hidden="true">).*?(</span>)',
                    r'\1⚙️\2',
                    line
                )
                changed += 1

        elif filename == "profile.html" and "Open Google Drive" in line:
            line = re.sub(
                r'^\s*.*Open Google Drive$',
                "            ☁️ Open Google Drive",
                line
            )
            changed += 1

        elif filename == "terms_conditions.html":
            if "Eligibility</h2>" in line:
                line = re.sub(
                    r'(<span aria-hidden="true">).*?(</span>)',
                    r'\1🧑‍💻\2',
                    line
                )
                changed += 1
            elif "Limitation of liability</h2>" in line:
                line = re.sub(
                    r'(<span aria-hidden="true">).*?(</span>)',
                    r'\1⚠️\2',
                    line
                )
                changed += 1

        elif filename == "withdrawl.html" and "<h1>Withdrawals" in line:
            line = "    <h1>Withdrawals 🏦</h1>"
            changed += 1

        lines[index] = line + ending

    expected = len(tasks)
    if changed != expected:
        print(f"CHECK REQUIRED: {filename}: expected {expected}, changed {changed}. File not saved.")
        continue

    path.write_text("".join(lines), encoding="utf-8")
    print(f"REPAIRED: {filename} ({changed} lines)")

print("\nExact Unicode repair finished.")
