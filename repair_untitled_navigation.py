from pathlib import Path
from datetime import datetime
import zipfile

path = Path("templates/Untitled-2.html")
lines = path.read_text(encoding="utf-8").splitlines(keepends=True)

# Backup before editing
backup = Path(
    "Untitled-2_backup_" +
    datetime.now().strftime("%Y%m%d_%H%M%S") + ".zip"
)

with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(path, arcname="Untitled-2.html")

print("Backup created:", backup)

replacements = {
    196: '    <a href="/">⌂ <span>Home</span></a>',
    198: '    <a href="/mini-videos">▶ <span>Mini Videos</span></a>',
    205: '    <a href="/subscriptions">▣ <span>Subscriptions</span></a>',
    207: '    <a href="/profile">♙ <span>You</span></a>',
}

for line_number, replacement in replacements.items():
    index = line_number - 1

    if index >= len(lines):
        raise SystemExit(f"ERROR: Line {line_number} does not exist.")

    ending = "\r\n" if lines[index].endswith("\r\n") else "\n" if lines[index].endswith("\n") else ""
    lines[index] = replacement + ending

path.write_text("".join(lines), encoding="utf-8")

print("Successfully repaired all four lines.")
