#!/usr/bin/env python3
"""Bucket-scaling probe (wave-6.3): does the adapter's output raster size
track the canvas size? Tiny canvas in -> if the output stays ~896x1184,
bucket selection IGNORES canvas scale and a 2x hero roll would buy
nothing (adapter-side change needed). If the output tracks the canvas,
a 2x canvas unlocks a bucket >= plate size (plate becomes a downscale)."""
import base64, io, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
from PIL import Image  # noqa: E402

from run_wave6_pilot import PILOT_EDIT_DIALECT, PILOT_MODEL, S_PATH, call_stage  # noqa: E402
from exp_substrate import b64_jpeg  # noqa: E402
from plate.constants import H, W  # noqa: E402

PW, PH = 264, 355  # 1760x2368 at /6.67
can = Image.open(S_PATH).convert("RGB").resize((PW, PH), Image.LANCZOS)
m = Image.new("L", (PW, PH), 255)  # all-changeable; content irrelevant to bucketing
mb = io.BytesIO(); m.save(mb, "PNG")
mask_url = "data:image/png;base64," + base64.b64encode(mb.getvalue()).decode()
t0 = time.time()
png = call_stage("edit",
                 "Make no changes to this sheet; keep it exactly as given.",
                 f"{PW}x{PH}", [b64_jpeg(can, PW * 6)],
                 extra_fields={"mask_url": mask_url}, omit_size=True)
sz = Image.open(io.BytesIO(png)).size if png else None
print(f"PROBE canvas={PW}x{PH} -> returned raster={sz} in {time.time()-t0:.1f}s")
