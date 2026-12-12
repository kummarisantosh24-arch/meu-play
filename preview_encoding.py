from pathlib import Path
import re

root = Path("templates")
pattern = re.compile(r"(?:Ã.|Â.|â.{1,2}|ðŸ.{1,2}|ï¸.{1,2})")

def repair_token(token):
    try:
        return token.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return token

def repair_line(line):
    return pattern.sub(
        lambda m: repair_token(m.group(0)),
        line
    )

files_found = 0

for path in sorted(root.rglob("*.html")):
    try:
        original = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        print(f"ENCODING ERROR: {path}")
        continue

    changed = []
    for number, line in enumerate(original.splitlines(), 1):
        fixed = repair_line(line)
        if fixed != line:
            changed.append((number, line, fixed))

    if changed:
        files_found += 1
        print(f"\nFILE: {path}")
        for number, old, new in changed[:12]:
            print(f"LINE {number}")
            print(" OLD:", old.strip())
            print(" NEW:", new.strip())

print(f"\nFiles with proposed repairs: {files_found}")
print("PREVIEW ONLY - no files were modified.")
