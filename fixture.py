"""Generate a KiCad 6 board and verify the split I2C fixture's routed topology."""
from pathlib import Path
from collections import defaultdict

NETS = ["", "3V3", "SDA_HOST", "SCL_HOST", "GND", "SDA_SENSOR", "SCL_SENSOR"]
# Each point is (x mm, y mm, net number), in board-local coordinates.
PARTS = {
    "J1": ("HOST", [(4, 9, 1), (4, 11.54, 2), (4, 14.08, 3), (4, 16.62, 4)]),
    "J2": ("SENSOR", [(46, 9, 1), (46, 11.54, 5), (46, 14.08, 6), (46, 16.62, 4)]),
    "JP1": ("SDA", [(23.73, 11.54, 2), (26.27, 11.54, 5)]),
    "JP2": ("SCL", [(23.73, 14.08, 3), (26.27, 14.08, 6)]),
    "R1": ("4k7", [(12, 3.92, 1), (12, 11.54, 2)]),
    "R2": ("4k7", [(18, 6.46, 1), (18, 14.08, 3)]),
}
# Split segments at pads and T junctions so connectivity is directly testable.
ROUTES = [
    (1, "B", [(4, 9), (12, 9), (18, 9), (46, 9)]),
    (1, "B", [(12, 3.92), (12, 9)]),
    (1, "B", [(18, 6.46), (18, 9)]),
    (2, "F", [(4, 11.54), (12, 11.54), (23.73, 11.54)]),
    (3, "F", [(4, 14.08), (18, 14.08), (23.73, 14.08)]),
    (4, "B", [(4, 16.62), (46, 16.62)]),
    (5, "F", [(26.27, 11.54), (46, 11.54)]),
    (6, "F", [(26.27, 14.08), (46, 14.08)]),
]


def validate():
    for net in range(1, len(NETS)):
        graph = defaultdict(set)
        pads = {(x, y) for _, pins in PARTS.values() for x, y, n in pins if n == net}
        for n, _, path in ROUTES:
            if n == net:
                for a, b in zip(path, path[1:]):
                    graph[a].add(b)
                    graph[b].add(a)
        seen = set()
        queue = [min(pads)]
        while queue:
            p = queue.pop()
            if p not in seen:
                seen.add(p)
                queue.extend(graph[p])
        if not (pads <= seen and seen == set(graph)):
            raise ValueError(f"unconnected {NETS[net]}")


def board():
    validate()
    out = ['''(kicad_pcb (version 20211014) (generator pcbnew)
 (general (thickness 1.6))
 (paper "A4")
 (layers
  (0 "F.Cu" signal) (31 "B.Cu" signal)
  (36 "B.SilkS" user "b.silkscreen") (37 "F.SilkS" user "f.silkscreen")
  (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user)
  (49 "F.Fab" user))
 (setup (pad_to_mask_clearance 0))
 (gr_rect (start 100 80) (end 150 104) (layer "Edge.Cuts") (width 0.05) (fill none))''']
    for n, name in enumerate(NETS):
        out.append(f' (net {n} "{name}")')
    font = '(effects (font (size 0.9 0.9) (thickness 0.15)))'
    for ref, (value, pins) in PARTS.items():
        x, y, _ = pins[0]
        offset = (1.27, -2.3 if ref == "JP1" else 2.3) if ref.startswith("JP") else (0, -2)
        out.append(f' (footprint "Edge:{ref}" (layer "F.Cu") (at {100+x} {80+y})')
        out.append(f'  (fp_text reference "{ref}" (at {offset[0]} {offset[1]}) (layer "F.SilkS") {font})')
        out.append(f'  (fp_text value "{value}" (at 0 0) (layer "F.Fab") hide {font})')
        for i, (px, py, net) in enumerate(pins, 1):
            shape = "rect" if i == 1 else "circle"
            out.append(f'  (pad "{i}" thru_hole {shape} (at {px-x:.2f} {py-y:.2f}) '
                       f'(size 1.8 1.8) (drill 1) (layers "*.Cu" "*.Mask") (net {net} "{NETS[net]}"))')
        out.append(" )")
    for net, layer, path in ROUTES:
        for (x, y), (u, v) in zip(path, path[1:]):
            w = 0.6 if net in (1, 4) else 0.35
            out.append(f' (segment (start {100+x} {80+y}) (end {100+u} {80+v}) '
                       f'(width {w}) (layer "{layer}.Cu") (net {net}))')
    for x, y, label in [(25, 21, "EDGE   /   I2C   /   REV A"), (37, 4, "3V3 ONLY")]:
        out.append(f' (gr_text "{label}" (at {100+x} {80+y}) (layer "F.SilkS") {font})')
    for x in (8, 42):
        for i, label in enumerate(["3V3", "SDA", "SCL", "GND"]):
            out.append(f' (gr_text "{label}" (at {100+x} {89+2.54*i}) (layer "F.SilkS") {font})')
    return "\n".join(out) + "\n)\n"


if __name__ == "__main__":
    Path("fixture.kicad_pcb").write_text(board())
