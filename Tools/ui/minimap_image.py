"""Minimap image for Hollow Pines from two top-down captures (run with the system python3: numpy + Pillow).

Inputs (written by ue_minimap.capture_map in the editor): Saved/Generated/Minimap/map_BaseColor.png and map_Normal.png,
orthographic, straight down, 25 400 cm wide (the playable square, boundary volumes at +-127 m), 2048 px (12.4 cm/px).
Image up = +X world, right = +Y world; the Normal capture stores world X, Y, Z in R, G, B.

Output: Saved/Generated/Minimap/T_Minimap_HollowPines.png - base colour shaded by a hillshade (light from the image's
top-left, high), a little more contrast and saturation, slightly darkened so the HUD markers read on it.

    python3 Tools/ui/minimap_image.py [dir]          (default Saved/Generated/Minimap)
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter


def make(folder):
    base = np.asarray(Image.open(os.path.join(folder, 'map_BaseColor.png')).convert('RGB')).astype(np.float32) / 255.0
    nrm = np.asarray(Image.open(os.path.join(folder, 'map_Normal.png')).convert('RGB')).astype(np.float32) / 255.0
    n = nrm * 2.0 - 1.0
    n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-6
    light = np.array([0.45, -0.45, 0.77])                     # world (X, Y, Z): from image top-left, high
    light /= np.linalg.norm(light)
    shade = np.clip(n[..., 0] * light[0] + n[..., 1] * light[1] + n[..., 2] * light[2], 0, 1)
    shade = 0.55 + 0.6 * (shade - shade.mean())
    img = ((base ** 2.2) * shade[..., None]) ** (1 / 2.2)
    grey = img.mean(axis=2, keepdims=True)
    img = grey + (img - grey) * 1.25                         # saturation
    img = (img - 0.5) * 1.15 + 0.47                           # contrast
    img = np.clip(img * 0.92, 0, 1)                           # darker for UI markers
    out = Image.fromarray((img * 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
    path = os.path.join(folder, 'T_Minimap_HollowPines.png')
    out.save(path)
    return path, out.size, (round(float(shade.min()), 2), round(float(shade.max()), 2))


if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, '..', '..', 'Saved', 'Generated', 'Minimap')
    print(make(os.path.abspath(folder)))
