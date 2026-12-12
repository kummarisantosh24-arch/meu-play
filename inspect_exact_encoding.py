from pathlib import Path

checks = {
    "premium.html": [712],
    "privacy_policy.html": [52, 74],
    "profile.html": [1219],
    "terms_conditions.html": [35, 82],
    "withdrawl.html": [17],
}

for filename, numbers in checks.items():
    path = Path("templates") / filename
    lines = path.read_text(encoding="utf-8").splitlines()

    print(f"\n===== {filename} =====")

    for number in numbers:
        line = lines[number - 1]
        print(f"Line {number}:")
        print("REPR:", repr(line))
        print("UNICODE:", " ".join(f"U+{ord(ch):04X}" for ch in line))
