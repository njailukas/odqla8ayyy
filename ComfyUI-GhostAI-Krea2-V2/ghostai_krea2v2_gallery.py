"""GhostAI Krea2 v2 Gallery: saves each result and shows it in the Ghost UI panel with earlier results, download and delete.
"Remove metadata" on (default) = a plain PNG, ready to post; off = prompt and workflow inside, like ComfyUI's Save Image.
Adapted from the GhostAI Free gallery."""

import json
import os
import re

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo

import folder_paths


def png_info(prompt, extra):
    """The prompt and the workflow as PNG text, the way ComfyUI's Save Image writes them: drag the photo into ComfyUI to
    open the workflow it was made with."""
    info = PngInfo()
    if prompt is not None:
        info.add_text("prompt", json.dumps(prompt))
    for k, v in (extra or {}).items():
        info.add_text(k, json.dumps(v))
    return info


def save_clean(images, prefix, info=None):
    """Like ComfyUI's Save Image (same '<prefix>_00001_.png' names); without info the PNG holds only the pixels."""
    out = folder_paths.get_output_directory()
    full, name, counter, sub, _ = folder_paths.get_save_image_path(prefix, out, images.shape[2], images.shape[1])
    saved = []
    for img in images:
        pil = Image.fromarray(np.clip(img.cpu().numpy() * 255.0, 0, 255).astype(np.uint8))
        fn = f"{name}_{counter:05}_.png"
        pil.save(os.path.join(full, fn), pnginfo=info, compress_level=4)
        saved.append({"filename": fn, "subfolder": sub, "type": "output"})
        counter += 1
    return saved


def clean_name(name):
    """A trigger word as a safe file name: letters, digits and dashes (M1ra, M1ra, Mira-2)."""
    n = re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9\-]", "-", (name or "").strip())).strip("-")[:40]
    return n


def save_named(images, prefix, name, info=None):
    """Saves '<Name>_1.png', '<Name>_2.png'... in the output folder's '<prefix>' subfolder (one folder per workflow,
    so its gallery only lists its own pictures). Without info: pixels only, no prompt or workflow inside."""
    sub = prefix
    full = os.path.join(folder_paths.get_output_directory(), sub)
    os.makedirs(full, exist_ok=True)
    pat = re.compile(rf"^{re.escape(name)}_(\d+)\.png$", re.I)
    n = max([int(m.group(1)) for f in os.listdir(full) if (m := pat.match(f))] or [0]) + 1
    saved = []
    for img in images:
        pil = Image.fromarray(np.clip(img.cpu().numpy() * 255.0, 0, 255).astype(np.uint8))
        fn = f"{name}_{n}.png"
        pil.save(os.path.join(full, fn), pnginfo=info, compress_level=4)
        saved.append({"filename": fn, "subfolder": sub, "type": "output"})
        n += 1
    return saved


class GhostAIKrea2V2Gallery:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "images": ("IMAGE",),
            "filename_prefix": ("STRING", {"default": "imagemaster"}),
        }, "optional": {
            "name": ("STRING", {"forceInput": True, "tooltip": "When connected (the character's trigger word), images are "
                     "saved as <name>_1.png, <name>_2.png... in a folder named after filename_prefix."}),
            "remove_metadata": ("BOOLEAN", {"default": True, "tooltip": "On: plain PNGs, ready to post. Off: the prompt and the workflow are saved inside the photo."}),
        }, "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO"}}

    RETURN_TYPES = ()
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Saves every image (with or without metadata) and shows it with earlier results, download and delete."

    def run(self, images, filename_prefix="imagemaster", name=None, remove_metadata=True, prompt=None, extra_pnginfo=None):
        nm = clean_name(name) if name is not None else ""
        info = None if remove_metadata else png_info(prompt, extra_pnginfo)
        saved = save_named(images, filename_prefix, nm, info) if nm else save_clean(images, filename_prefix, info)
        h, w = images.shape[1], images.shape[2]
        return {"ui": {"g2x_images": saved, "g2x_size": [f"{w}x{h}"], "g2x_clean": [bool(remove_metadata)], "images": saved}}


NODE_CLASS_MAPPINGS = {"GhostAIKrea2V2Gallery": GhostAIKrea2V2Gallery}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2V2Gallery": "GhostAI Gallery (Krea2)"}
