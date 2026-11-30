"""Sniper scope reticle (offline, PIL): Tools/ui/out/T_ForestScopeReticle.png, imported as /ForestOps/UI/T_ForestScopeReticle.

Square RGBA, black everywhere outside the round lens and for the reticle lines, transparent glass inside. Duplex
reticle (thick outer posts, thin centre cross) with mil-dots, plus the darkened rim of a real eyepiece. Drawn 4x
supersampled and downsampled for clean anti-aliasing. UForestOpsScopeComponent shows it at the viewport height.
"""
import os

import numpy as np
from PIL import Image

N = 1024
S = 4
HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    n = N * S
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n * 2.0 - 1.0          # -1..1, y down
    r = np.hypot(xx, yy)
    alpha = np.zeros((n, n))
    # glass edge: soft dark rim (exit pupil shadow), opaque outside the lens
    alpha = np.maximum(alpha, np.clip((r - 0.80) / (0.975 - 0.80), 0.0, 1.0) ** 2.2 * 0.85)
    alpha[r >= 0.975] = 1.0
    px = 2.0 / N                                                   # one output pixel in -1..1 units
    thin = 0.75 * px
    thick = 3.2 * px
    post_start = 0.34
    ax, ay = np.abs(xx), np.abs(yy)
    lines = ((ax < thin) | (ay < thin))
    posts = ((ax < thick) & (ay > post_start)) | ((ay < thick) & (ax > post_start))
    alpha[(lines | posts) & (r < 0.975)] = np.maximum(alpha[(lines | posts) & (r < 0.975)], 0.92)
    # mil-dots along both lines, 1 mil = 0.055 of the lens radius
    for k in range(1, 6):
        d = k * 0.055
        for cx, cy in ((d, 0), (-d, 0), (0, d), (0, -d)):
            dot = np.hypot(xx - cx, yy - cy) < 2.4 * px
            alpha[dot] = 0.92
    img = np.zeros((n, n, 4), np.uint8)
    img[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    out = Image.fromarray(img, 'RGBA').resize((N, N), Image.LANCZOS)
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    path = os.path.join(HERE, 'out', 'T_ForestScopeReticle.png')
    out.save(path)
    print(path)


if __name__ == '__main__':
    main()
