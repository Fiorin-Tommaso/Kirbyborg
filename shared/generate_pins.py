from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def generate(text):
    names = sorted(
        set(re.findall(r"\b((?:TODO_)?PIN_[A-Z0-9_]+)\b", text))
        - {"TODO_PIN_", "PIN_"}
    )
    if any("D2" in name for name in names):
        raise ValueError("D2 pin assignment requires explicit user instructions")
    assignments = {}
    for line in text.splitlines():
        columns = line.split("|")
        if len(columns) != 7:
            continue
        match = re.fullmatch(r"((?:TODO_)?PIN_[A-Z0-9_]+)\s*=\s*(\d+)", columns[3].strip().strip("`"))
        if match:
            name, value = match[1], int(match[2])
            if columns[5].strip() != "certo" or not 0 <= value <= 69:
                raise ValueError("Numeric pins require a verified row and a valid Mega pin")
            if name in assignments and assignments[name] != value:
                raise ValueError("Conflicting pin assignments")
            assignments[name] = value
    for name in names:
        if not name.startswith("TODO_") and name not in assignments:
            raise ValueError(f"Verified pin symbol {name} missing verified assignment")
    lines = ["#pragma once", "", "#include <stdint.h>", "", "namespace rescue {", "constexpr int16_t UNASSIGNED_PIN = -1;"]
    lines += [f"constexpr int16_t {name} = {assignments.get(name, 'UNASSIGNED_PIN')};" for name in names]
    lines += ["constexpr uint8_t I2C_SDA_PIN = 20;", "constexpr uint8_t I2C_SCL_PIN = 21;", "}", ""]
    return "\n".join(lines)


def main():
    content = generate((ROOT / "docs/hardware/PINOUT.md").read_text(encoding="utf-8"))
    with (ROOT / "firmware/include/pins.h").open("w", encoding="utf-8", newline="\n") as output:
        output.write(content)
    print("Generated pins from verified rows; unknown pins remain unassigned; D2 untouched")


if __name__ == "__main__":
    main()
