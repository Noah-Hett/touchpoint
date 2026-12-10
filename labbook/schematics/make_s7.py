#!/usr/bin/env python3
"""Schematic S7 (four-channel MCP6004 front end) and its breadboard layout.

S7's channel drawing is S6 channel 1 with the parts changed; the breadboard layout and the hole list
are generated from one table of parts, so the picture and the list can't disagree.
Run: python3 labbook/schematics/make_s7.py
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ---------------------------------------------------------------- S7 schematic
CHANNELS = [  # name, disc, op-amp section, + pin, - pin, out pin, analog in
    ("1", "Disc 1", "A", 3, 2, 1, 0),
    ("2", "Disc 2", "B", 5, 6, 7, 1),
    ("3", "Disc 3", "C", 10, 9, 8, 2),
    ("4", "Disc 4", "D", 12, 13, 14, 3),
]


def schematic():
    s6 = (HERE / "s6_full_two_disc.svg").read_text()
    head, rest = s6.split('<text class="hd" x="20" y="20">', 1)
    ch1 = rest.split('<text class="hd" x="20" y="370">', 1)[0]
    style = head[head.index("<style>"):head.index("</style>") + 8]
    subs = [
        ("Channel 1: disc 1 → LM358 A → Bela analog in 0  (gain 3.0)",
         "One channel, built 4 times on one MCP6004 (gain 3.0; pins in the table)"),
        (">Bela analog in 0<", ">Bela analog in n<"),
        (">Vref1<", ">Vref n<"),
        (">100 kΩ<", ">Rb 1 MΩ *<"),
        (">Disc 1<", ">Disc n<"),
        (">LM358 A<", ">MCP6004<"),
        (">5 V<", ">3.3 V<"),
        ('x="403" y="138" text-anchor="end" dominant-baseline="central">3<',
         'x="403" y="138" text-anchor="end" dominant-baseline="central">+in<'),
        ('x="403" y="178" text-anchor="end" dominant-baseline="central">2<',
         'x="403" y="178" text-anchor="end" dominant-baseline="central">−in<'),
        ('x="500" y="158" dominant-baseline="central">1<', 'x="500" y="158" dominant-baseline="central">out<'),
        ('x="456" y="122" dominant-baseline="central">8<', 'x="456" y="122" dominant-baseline="central">pin 4<'),
        ('x="456" y="212" dominant-baseline="central">4<', 'x="456" y="212" dominant-baseline="central">pin 11<'),
        # input protection: the two 1N4148 clamps are replaced by Rs in series with the + input
        ('<line x1="350" y1="150" x2="350" y2="132"/><polygon points="340,132 360,132 350,114"/>'
         '<line x1="340" y1="114" x2="360" y2="114"/><line x1="350" y1="114" x2="350" y2="80"/>', ''),
        ('<line x1="350" y1="150" x2="350" y2="176"/><line x1="340" y1="176" x2="360" y2="176"/>'
         '<polygon points="340,194 360,194 350,176"/><line x1="350" y1="194" x2="350" y2="210"/>'
         '<line x1="338" y1="210" x2="362" y2="210"/><line x1="342" y1="216" x2="358" y2="216"/>'
         '<line x1="346" y1="222" x2="354" y2="222"/>', ''),
        ('<line x1="350" y1="80" x2="450" y2="80"/>', ''),
        ('<circle cx="350" cy="150" r="3.5" fill="#222"/>', ''),
        ('<line x1="260" y1="150" x2="410" y2="150"/>',
         '<line x1="260" y1="150" x2="330" y2="150"/><line x1="380" y1="150" x2="410" y2="150"/>'),
        ('<rect class="r" x="200" y="140" width="60" height="20" rx="2"/>',
         '<rect class="r" x="200" y="140" width="60" height="20" rx="2"/>'
         '<rect class="r" x="330" y="140" width="50" height="20" rx="2"/>'),
        ('<text class="ts" x="336" y="123" text-anchor="end" dominant-baseline="central">1N4148</text>'
         '<text class="ts" x="336" y="186" text-anchor="end" dominant-baseline="central">1N4148</text>',
         '<text class="ts" x="355" y="128" text-anchor="middle" dominant-baseline="central">Rs 100 kΩ †</text>'),
    ]
    for a, b in subs:
        assert a in ch1, a
        ch1 = ch1.replace(a, b)
    W, H = 680, 730
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           "<title>S7: four-channel MCP6004 front end</title>", style,
           f'<rect width="{W}" height="{H}" fill="#fff"/>',
           '<text class="hd" x="20" y="20">' + ch1]
    y = 360
    out.append(f'<text class="hd" x="20" y="{y}">The four channels (one MCP6004, quad, DIP-14)</text>')
    cols = [20, 110, 190, 270, 350, 430, 520]
    hdr = ["Channel", "Disc", "Section", "+in pin", "−in pin", "out pin", "Bela analog in"]
    y += 26
    for x, h in zip(cols, hdr):
        out.append(f'<text class="th" x="{x}" y="{y}">{h}</text>')
    for c in CHANNELS:
        y += 20
        for x, v in zip(cols, c):
            out.append(f'<text class="ts" x="{x}" y="{y}">{v}</text>')
    notes = [
        "Supply: MCP6004 pin 4 = 3.3 V (Bela P9 pin 3), pin 11 = GND (P9 pin 1); 100 nF from pin 4 to pin 11 at the chip.",
        "Every channel has its own Vref divider (1 kΩ / 1 kΩ from 3.3 V, 100 nF): a shared Vref gave −16 dB crosstalk (§9).",
        "† Input protection: Rs 100 kΩ in series with + in, using the MCP6004's own input protection diodes",
        "  (only 4 × 1N4148 available, 8 needed). Datasheet DS20001733 limits input current to ±2 mA: Rs holds it",
        "  there up to ≈ 200 V from the disc. Noise of 100 kΩ (40 nV/√Hz) and offset (0.1 µV) are negligible.",
        "Gain = 1 + Rf / (Rg + 500 Ω) = 1 + 5 k / 2.5 k = 3.0 on every channel to start; set per disc in step 12b.",
        "* Rb: 1 MΩ for the new 20 mm discs (14 nF): with 100 kΩ the bias would cut below 1/(2π·100k·14n) ≈ 114 Hz,",
        "  inside the tap band; 1 MΩ moves that to ≈ 11 Hz. The MCP6004's 1 pA bias current gives only 1 µV offset.",
        "  Step 12a (old discs, swap the op-amp only) keeps 100 kΩ.",
        "Output: 10 kΩ + 10 nF low-pass (≈1.6 kHz) at each analog input, as S5. Op-amp output can't exceed 3.3 V,",
        "  so it can never go beyond the 4.096 V analog input range.",
        "MCP6004 pins (notch at the left, pin 1 bottom-left): 1 out A, 2 −A, 3 +A, 4 VDD, 5 +B, 6 −B, 7 out B,",
        "  8 out C, 9 −C, 10 +C, 11 VSS, 12 +D, 13 −D, 14 out D.",
    ]
    y += 30
    for n in notes:
        out.append(f'<text class="ts" x="20" y="{y}">{n}</text>')
        y += 17
    out.append("</svg>")
    (HERE / "s7_four_channel_mcp6004.svg").write_text("\n".join(out))


# ---------------------------------------------------------------- breadboard
P = 18                 # hole pitch (px)
X0 = 200               # x of column 1
NCOL = 63
YC = 330               # centre of the gap
GAP = 1.7 * P          # centre of the gap to rows e/f


def X(c):
    return X0 + (c - 1) * P


def Y(half, k):
    """half 'b' (rows e..a, below the gap) or 't' (rows f..j, above); k 0..4 from the gap.
    k = 6: GND rail (inner), k = 7: 3.3 V rail (outer)."""
    d = GAP + P * k + (P * 0.6 if k >= 6 else 0)
    return YC + d if half == "b" else YC - d


ROWS = {"b": "edcba", "t": "fghij"}


def hole_name(c, half, k):
    if k == 6:
        return f"{'top' if half == 't' else 'bottom'} GND rail"
    if k == 7:
        return f"{'top' if half == 't' else 'bottom'} 3.3 V rail"
    return f"{ROWS[half][k]}{c}"


# Left-hand channel template, in (column, k) with the chip's out/−/+ pins at columns 30/31/32, row k0.
# kinds: R resistor, C capacitor, D diode (first end = anode), J flat jumper wire, F flying lead (label)
TEMPLATE = [
    ("R", "Rf 5k", (30, 1), (31, 1)),
    ("R", "10k", (30, 2), (26, 2)),
    ("C", "10n", (26, 1), (24, 6)),
    ("F", "→ Bela analog in {ain}", (26, 0), None),
    ("J", "−in", (31, 3), (20, 3)),
    ("J", "+in", (32, 4), (14, 4)),
    ("R", "Rg 2k", (20, 1), (18, 1)),
    ("R", "Rb 1M", (16, 1), (17, 1)),
    ("J", "Vref", (17, 0), (18, 0)),
    ("R", "1k", (18, 2), (21, 7)),
    ("R", "1k", (18, 3), (19, 6)),
    ("C", "100n", (17, 2), (17, 6)),
    ("F", "{disc} red", (16, 0), None),
    ("R", "Rs 100k", (16, 2), (14, 2)),    # series protection: disc node (col 16) → + input (col 14)
    ("F", "{disc} black", (13, 6), None),
]
# (section, side, half, disc, analog in)
PLACE = [("A", "L", "b", "Disc 1", 0), ("B", "R", "b", "Disc 2", 1),
         ("C", "R", "t", "Disc 3", 2), ("D", "L", "t", "Disc 4", 3)]
CHIP_COLS = range(30, 37)


def mapc(c, side):
    return c if side == "L" else 66 - c


def breadboard():
    W = X(NCOL) + 70
    H = 2 * YC + 10
    used = {}
    parts = []          # (kind, label, (c, half, k), (c, half, k) or None, section)

    def take(c, half, k, what):
        if k >= 6:
            return
        key = (c, half, k)
        assert key not in used, f"hole {hole_name(*key)} used twice: {used[key]} and {what}"
        used[key] = what

    # chip pins
    for i, c in enumerate(CHIP_COLS):
        take(c, "b", 0, f"MCP6004 pin {i + 1}")
        take(c, "t", 0, f"MCP6004 pin {14 - i}")
    for sec, side, half, disc, ain in PLACE:
        for kind, label, a, b in TEMPLATE:
            label = label.format(ain=ain, disc=disc)
            A = (mapc(a[0], side), half, a[1])
            B = (mapc(b[0], side), half, b[1]) if b else None
            take(*A, f"{sec}: {label}")
            if B:
                take(*B, f"{sec}: {label}")
            parts.append((kind, label, A, B, sec))
    # power: VDD pin 4 (bottom, col 33) to the 3.3 V rail; VSS pin 11 (top, col 33) to GND; decoupling across the chip
    extra = [("J", "VDD", (33, "b", 4), (33, "b", 7), "P"), ("J", "VSS", (33, "t", 4), (33, "t", 6), "P"),
             ("C", "100n", (33, "b", 1), (33, "t", 1), "P"),
             ("J", "3.3 V", (2, "t", 7), (2, "b", 7), "P"), ("J", "GND", (3, "t", 6), (3, "b", 6), "P"),
             ("F", "3.3 V from Bela P9 pin 3", (1, "t", 7), None, "P"), ("F", "GND from Bela P9 pin 1", (1, "t", 6), None, "P")]
    for kind, label, A, B, sec in extra:
        take(*A, label)
        if B:
            take(*B, label)
        parts.append((kind, label, A, B, sec))
    # flat jumpers lie on the board: they must not pass over a hole that is in use
    for kind, label, A, B, sec in parts:
        if kind == "J" and B and A[1] == B[1] and A[2] == B[2]:
            lo, hi = sorted((A[0], B[0]))
            for c in range(lo + 1, hi):
                assert (c, A[1], A[2]) not in used, f"jumper {sec} {label} passes over used hole {hole_name(c, A[1], A[2])}"
        if kind == "J" and B and A[0] == B[0] and A[1] == B[1]:
            lo, hi = sorted((A[2], B[2]))
            for k in range(lo + 1, min(hi, 5)):
                assert (A[0], A[1], k) not in used, f"jumper {sec} {label} passes over used hole {hole_name(A[0], A[1], k)}"

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H + 150}" viewBox="0 0 {W} {H + 150}">',
         "<title>S7 breadboard layout</title>",
         "<style>.t{font:11px Helvetica,Arial,sans-serif;fill:#222}.s{font:10px Helvetica,Arial,sans-serif;fill:#555}"
         ".h{font:500 14px Helvetica,Arial,sans-serif;fill:#0F6E56}</style>",
         f'<rect width="{W}" height="{H + 150}" fill="#fff"/>',
         f'<rect x="{X(1) - 22}" y="{Y("t", 7) - 18}" width="{X(NCOL) - X(1) + 44}" height="{Y("b", 7) - Y("t", 7) + 36}" rx="8" fill="#f4f1ea" stroke="#ccc"/>']
    for half in "tb":
        for k, colr in ((6, "#2a62c9"), (7, "#d33")):
            y = Y(half, k)
            off = -9 if (half == "t") == (k == 7) else 9
            o.append(f'<line x1="{X(1)}" y1="{y + off * 0.8}" x2="{X(NCOL)}" y2="{y + off * 0.8}" stroke="{colr}" stroke-width="1.2"/>')
            o.append(f'<text class="t" x="{X(NCOL) + 8}" y="{y + 3}" fill="{colr}">{"+3.3" if k == 7 else "GND"}</text>')
    for c in range(1, NCOL + 1):
        for half in "tb":
            for k in (0, 1, 2, 3, 4, 6, 7):
                o.append(f'<rect x="{X(c) - 2.5}" y="{Y(half, k) - 2.5}" width="5" height="5" fill="#bbb"/>')
        if c % 5 == 0 or c == 1:
            o.append(f'<text class="s" x="{X(c)}" y="{Y("t", 7) - 22}" text-anchor="middle">{c}</text>')
            o.append(f'<text class="s" x="{X(c)}" y="{Y("b", 7) + 30}" text-anchor="middle">{c}</text>')
    for half in "tb":
        for k in range(5):
            o.append(f'<text class="s" x="{X(1) - 12}" y="{Y(half, k) + 3}" text-anchor="middle">{ROWS[half][k]}</text>')
    # chip
    o.append(f'<rect x="{X(30) - 8}" y="{Y("t", 0) + 3}" width="{X(36) - X(30) + 16}" height="{Y("b", 0) - Y("t", 0) - 6}" rx="2" fill="#333"/>')
    o.append(f'<circle cx="{X(30) - 2}" cy="{YC}" r="3" fill="#777"/>')
    o.append(f'<text x="{X(31.2)}" y="{YC + 4}" text-anchor="middle" style="font:10px Helvetica;fill:#fff">MCP6004</text>')
    jcol = {"−in": "#2e9d48", "+in": "#e0a400", "Vref": "#8a5cc2", "VDD": "#d33", "VSS": "#2a62c9", "3.3 V": "#d33", "GND": "#2a62c9"}
    layers = {"J": [], "R": [], "C": [], "D": [], "F": []}
    for kind, label, A, B, sec in parts:
        x1, y1 = X(A[0]), Y(A[1], A[2])
        if kind == "F":
            col = "#c0392b"
            if A[2] < 6:          # into the centre gap: top-half labels above the middle, bottom-half below
                ty = YC - 6 if A[1] == "t" else YC + 14
                ly = YC - 3 if A[1] == "t" else YC + 3
                layers["F"].append(f'<line x1="{x1}" y1="{y1}" x2="{x1}" y2="{ly}" stroke="{col}" stroke-width="2"/>'
                                   f'<circle cx="{x1}" cy="{y1}" r="3" fill="{col}"/>'
                                   f'<text class="t" x="{x1}" y="{ty}" text-anchor="middle" fill="{col}">{label}</text>')
            elif A[0] <= 2:       # power from the Bela, label to the left of the board
                layers["F"].append(f'<line x1="{x1}" y1="{y1}" x2="{x1 - 40}" y2="{y1}" stroke="{col}" stroke-width="2"/>'
                                   f'<circle cx="{x1}" cy="{y1}" r="3" fill="{col}"/>'
                                   f'<text class="t" x="{x1 - 44}" y="{y1 + 4}" text-anchor="end" fill="{col}">{label}</text>')
            else:                 # piezo black lead into a GND rail, label outside the board
                dy = -34 if A[1] == "t" else 34
                layers["F"].append(f'<line x1="{x1}" y1="{y1}" x2="{x1}" y2="{y1 + dy}" stroke="{col}" stroke-width="2"/>'
                                   f'<circle cx="{x1}" cy="{y1}" r="3" fill="{col}"/>'
                                   f'<text class="t" x="{x1}" y="{y1 + dy + (12 if dy > 0 else -4)}" text-anchor="middle" fill="{col}">{label}</text>')
            continue
        x2, y2 = X(B[0]), Y(B[1], B[2])
        if kind == "J":
            layers["J"].append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{jcol.get(label, "#555")}" stroke-width="3.2" stroke-linecap="round" opacity="0.9"/>')
            continue
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        import math
        ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
        L = math.hypot(x2 - x1, y2 - y1)
        g = [f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#666" stroke-width="1.3"/>',
             f'<circle cx="{x1}" cy="{y1}" r="2.4" fill="#444"/><circle cx="{x2}" cy="{y2}" r="2.4" fill="#444"/>']
        bl = min(22, max(8, L - 8))
        t = f'translate({mx},{my}) rotate({ang})'
        if kind == "R":
            g.append(f'<rect transform="{t}" x="{-bl / 2}" y="-3.5" width="{bl}" height="7" rx="3" fill="#e8d3a3" stroke="#a88"/>')
        elif kind == "C":
            g.append(f'<rect transform="{t}" x="-4" y="-5" width="8" height="10" rx="4" fill="#4a90d9" stroke="#2a62c9"/>')
        else:  # diode, band at the cathode (second end)
            g.append(f'<rect transform="{t}" x="{-bl / 2}" y="-3" width="{bl}" height="6" fill="#d45" stroke="#922"/>'
                     f'<rect transform="{t}" x="{bl / 2 - 3}" y="-3" width="2.5" height="6" fill="#111"/>')
        # value label beside the body
        nx, ny = -math.sin(math.radians(ang)), math.cos(math.radians(ang))
        lx, ly = mx + nx * 9, my + ny * 9 + 3
        if abs(ang) < 20 or abs(abs(ang) - 180) < 20:
            lx, ly = mx, my - 6
        if kind != "D" and sec != "P":     # diodes and the chip's decoupling cap are named in the legend
            g.append(f'<text class="s" x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle">{label}</text>')
        layers[kind].extend(g)
    for k in ("J", "R", "C", "D", "F"):
        o.extend(layers[k])
    # section labels
    for sec, side, half, disc, ain in PLACE:
        x = X(mapc(22, side))
        y = Y(half, 7) + (52 if half == "b" else -46)
        o.append(f'<text class="h" x="{x}" y="{y}" text-anchor="middle">Channel {ain + 1}: {disc} → op-amp {sec} → analog in {ain}</text>')
    y = H + 50
    for line in ["Flat coloured lines are jumper wires lying on the board (yellow +in, green −in, purple Vref link, red/blue power).",
                 "Resistors (beige) and capacitors (blue) stand above the board and may cross wires. No diodes: Rs 100k protects each + input.",
                 "The capacitor across the chip is the 100 nF supply decoupling, pin 4 (e33) to pin 11 (f33).",
                 "Chip notch at the left: pin 1 is bottom-left (e30), pin 14 top-left (f30). Rows e/f are next to the centre gap.",
                 "Both rail pairs: outer = 3.3 V, inner = GND, joined left (columns 2, 3). Hole-by-hole list: breadboard_s7_holes.md.",
                 "Some breadboards split each rail in the middle (a gap in the printed line): if yours does, bridge each rail across the gap.",
                 "Step 12a (old discs, op-amp swap only): fit channels 1–2 only, with Rb 100k and channel 2's Rf 10k, as now."]:
        o.append(f'<text class="t" x="{X(1) - 22}" y="{y}">{line}</text>')
        y += 16
    o.append("</svg>")
    (HERE / "s7_breadboard.svg").write_text("\n".join(o))

    # hole list
    md = ["# S7 breadboard: hole-by-hole list", "",
          "Generated by `make_s7.py` from the same table as `s7_breadboard.svg`. Rows e/f are next to the centre gap; "
          "the chip sits in columns 30–36 with its notch at the left (pin 1 = e30).", ""]
    md += ["## Power and chip", "", "| Part | From | To |", "|---|---|---|"]
    for kind, label, A, B, sec in parts:
        if sec == "P":
            md.append(f"| {label} | {hole_name(*A)} | {hole_name(*B) if B else 'off board'} |")
    md.append("| MCP6004 | pin 1 in e30 … pin 7 in e36 | pin 8 in f36 … pin 14 in f30 |")
    names = {"R": "resistor", "C": "capacitor", "D": "diode (band at 'To')", "J": "jumper wire", "F": "lead"}
    for sec, side, half, disc, ain in PLACE:
        md += ["", f"## Channel {ain + 1}: {disc}, op-amp {sec}, Bela analog in {ain}", "",
               "| Part | Value | From | To |", "|---|---|---|---|"]
        for kind, label, A, B, s in parts:
            if s == sec:
                md.append(f"| {names[kind]} | {label} | {hole_name(*A)} | {hole_name(*B) if B else 'off board'} |")
    (HERE / "breadboard_s7_holes.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    schematic()
    breadboard()
    print("wrote s7_four_channel_mcp6004.svg, s7_breadboard.svg, breadboard_s7_holes.md")
