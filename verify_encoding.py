from pathlib import Path
from jinja2 import Environment, TemplateSyntaxError

root = Path("templates")
env = Environment()

bad_markers = (
    "Ã", "Â", "â", "ðŸ", "ï¸", "�",
    "”™", "”€", "”œ", "”˜"
)

syntax_errors = []
suspicious_lines = []

for path in sorted(root.rglob("*.html")):
    content = path.read_text(encoding="utf-8")

    try:
        env.parse(content)
    except TemplateSyntaxError as error:
        syntax_errors.append((path, error.lineno, error.message))

    for number, line in enumerate(content.splitlines(), 1):
        if any(marker in line for marker in bad_markers):
            suspicious_lines.append((path, number, line.strip()))

print("\n===== JINJA TEMPLATE CHECK =====")
if syntax_errors:
    for path, line, message in syntax_errors:
        print(f"ERROR: {path} line {line}: {message}")
else:
    print("All HTML templates passed Jinja syntax parsing.")

print("\n===== REMAINING SUSPICIOUS CHARACTERS =====")
for path, number, line in suspicious_lines:
    print(f"\n{path} | line {number}")
    print(line[:350])

if not suspicious_lines:
    print("No suspicious encoding markers found.")

print("\n===== SUMMARY =====")
print("Jinja errors:", len(syntax_errors))
print("Suspicious lines:", len(suspicious_lines))
