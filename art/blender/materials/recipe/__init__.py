"""Fabric and haberdashery presets for Blender 5.3 / Cycles.

One library per build. Only requested images are generated, once per library.
No model, material slots, lighting or filesystem output are owned by this API.
"""
import json
from pathlib import Path

import bpy
import numpy as np

from . import shaders, weave

PRESETS = "design/presets.json"


class Library:
    """Build editable materials, sharing packed images but not shader nodes."""

    def __init__(self, label="Textile"):
        self.label = label
        path = Path(__file__).resolve().parents[1] / PRESETS
        self.presets = json.loads(path.read_bytes())
        self._images = {}

    def material(self, name):
        return bpy.data.materials.new(f"{self.label} / {name}")

    def pack(self, name, rgb):
        """Pack a linear three-channel data tile, never a colour-managed photograph."""
        name = f"{self.label} | {name}"
        h,w = rgb.shape[:2]
        img = bpy.data.images.new(name,w,h,alpha=False)
        img.colorspace_settings.name = 'Non-Color'
        img.pixels.foreach_set(np.dstack([rgb,np.ones((h,w))]).clip(0,1).astype('f').ravel())
        img.pack()
        return img

    def image(self, generator, *args):
        """Cache by function and its options, not by the display name in bpy.data."""
        key = (generator, *args)
        if key not in self._images:
            self._images[key] = self.pack(*generator(*args))
        return self._images[key]

    def fabric(self, preset, *, name=None, rgb=None, uv="Warp", gather=None, finish=None):
        """Build one surface. Grain UV: one repeat per 40 mm; U follows the warp.

        Supply a named UV layer, or None for the active render UV with Warp tangent.
        Georgette takes an optional gather chart. A finish can apply the garment's
        own sewing maps to the base colour and normal before the final reflections.
        """
        settings = self.presets["cloth"][preset].copy()
        if rgb is not None:
            settings["rgb"] = rgb
        if gather is not None and settings["ground"] != "georgette":
            raise ValueError("Only georgette has a gather chart")
        mat = shaders.cloth(self, name or preset, **settings, uv=uv, gather=gather, finish=finish)
        shaders.arrange(mat)
        return mat

    def notion(self, preset, *, name=None):
        """Build a pearl, gem or metal surface; chase and foil use their own UVs."""
        mat = shaders.jewel(self, name or preset, preset, **self.presets["notions"][preset])
        shaders.arrange(mat)
        return mat

    def jacquard(self, pattern, *, name="Jacquard", uv="Warp", seam=None, tile_name="Reversing satin"):
        """Float reversal from a 2D repeating 0–1 card. One 49 mm repeat per unit."""
        image = self.pack(tile_name, weave.damask(pattern))
        mat = shaders.damask(self, name, image, uv, seam)
        shaders.arrange(mat)
        return mat

    def open_reverse(self):
        """Single optical ply: a transparent back for solidified net or sheer cloth."""
        mat = shaders.open_reverse(self)
        shaders.arrange(mat)
        return mat
