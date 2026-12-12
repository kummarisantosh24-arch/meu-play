from pathlib import Path

root = Path("templates")

# Only unambiguous character repairs.
replacements = {
    "Â·": "·",
    "â€”": "—",
    "â€“": "–",
    "â†’": "→",
    "â†": "←",
    "â€œ": "“",
    "â€\x9d": "”",
    "â€": "”",
    "â–¶": "▶",
    "â‹®": "⋮",
    "â˜°": "☰",
    "âŒ•": "⌕",
    "â™«": "♫",
    "âœ”": "✔",
    "âœ“": "✓",
    "â™›": "♛",
    "âš™": "⚙",
    "âš–": "⚖",
    "âš ": "⚠",
    "Â©": "©",
}

count = 0

for path in root.rglob("*.html"):
    original = path.read_text(encoding="utf-8")
    updated = original

    for old, new in replacements.items():
        updated = updated.replace(old, new)

    if updated != original:
        path.write_text(updated, encoding="utf-8", newline="")
        count += 1
        print("Updated:", path)

print(f"\nFiles updated: {count}")
print("UTF-8 repair completed for safe character replacements.")
