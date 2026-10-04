# enclosures/

Printed parts, started at **M6** (inputs arrive earlier):

- `frame_back.scad` — holds the PIM774 into the 12×16" frame backing,
  LiPo bay (4× 18650 holder + disconnect), XIAO + button-bar carrier,
  cable channel from the panel header edge to the MCU, service hatch.
  Dimensions to be captured at M1 (panel board thickness, connector
  positions, mat line per upstream `docs/hardware.md`).
- `pi_weatherbox.scad` — sealed Pi 4B box: USB mic port/grille, cable
  glands, silicone gasket joints, vent strategy TBD (membrane breather vs
  desiccant chamber), antenna clearance zone, pole/eave mount.

Conventions: metric, PETG frame back / ABS-ES or ASA weatherbox (sun UV),
0.2 mm layers, 3 walls, snap or M3 fasteners, tolerances for 1.18–2 mm
connectors. Each part gets a `*_notes.md` with measured source dimensions.

Seeds (D-017, reference-only since D-021): AvianVisitors `frame/hardware/` —
`BirdMic.step` + `birdMicPrint.3mf`, `BirdPicBacking.step`, `MicMount.3mf`
(CAD geometry only; the AV software is retired. Credit Twarner491/AvianVisitors
in the part notes).

Placeholder until M6.
