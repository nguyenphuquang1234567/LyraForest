"""Hit vignette (offline, PIL): Tools/ui/out/T_ForestDamageVignette.png, imported as /ForestOps/UI/T_ForestDamageVignette.

16:9 RGBA, dark blood red; alpha grows from a clear centre to opaque screen edges (elliptical, so the corners are the
darkest), with a little low-frequency mottling so it reads as blood rather than a flat gradient.
UForestOpsDamageFeedbackComponent stretches it over the game view and animates its opacity.
"""
import os

import numpy as np
from PIL import Image

W, H = 1024, 576
HERE = os.path.dirname(os.path.abspath(__file__))


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def main():
    yy, xx = np.mgrid[0:H, 0:W]
    u = (xx + 0.5) / W * 2.0 - 1.0
    v = (yy + 0.5) / H * 2.0 - 1.0
    r = np.sqrt(u * u + v * v)                          # 0 centre, 1 edge midpoints, 1.41 corners
    rng = np.random.default_rng(7)
    noise = rng.random((H // 32 + 2, W // 32 + 2))
    noise = np.array(Image.fromarray((noise * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)) / 255.0
    alpha = smoothstep(0.42, 1.25, r + 0.10 * (noise - 0.5)) ** 1.3
    rgb = np.zeros((H, W, 3))
    rgb[..., 0] = 0.55 + 0.15 * noise                   # deep red, slightly uneven
    rgb[..., 1] = 0.02
    rgb[..., 2] = 0.02
    img = np.dstack([rgb, alpha])
    out = os.path.join(HERE, 'out')
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, 'T_ForestDamageVignette.png')
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), 'RGBA').save(path)
    print(path)


if __name__ == '__main__':
    main()
