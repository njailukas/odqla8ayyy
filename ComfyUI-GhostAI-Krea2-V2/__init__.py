"""GhostAI Krea2: Image Master for Krea 2 (Krea2Realism) with a character LoRA. Photo to Image and Prompt to Image,
built from ComfyUI's own nodes plus these GhostAI nodes only."""
import os

import folder_paths

# Depth Anything V2 weights: models/depth_anything (or the depth_anything entry in extra_model_paths.yaml)
if "depth_anything" not in folder_paths.folder_names_and_paths:
    folder_paths.add_model_folder_path("depth_anything", os.path.join(folder_paths.models_dir, "depth_anything"))
# ... or depth_anything next to the volume's other Krea2 models
for _d in folder_paths.get_folder_paths("diffusion_models"):
    _vol = os.path.join(os.path.dirname(os.path.normpath(_d)), "depth_anything")
    if os.path.isdir(_vol) and _vol not in folder_paths.get_folder_paths("depth_anything"):
        folder_paths.add_model_folder_path("depth_anything", _vol)
# the upscaler's RealESRGAN_x2.pth: models/upscale_models, or upscale_models next to the volume's other Krea2 models
for _d in folder_paths.get_folder_paths("diffusion_models"):
    _vol = os.path.join(os.path.dirname(os.path.normpath(_d)), "upscale_models")
    if os.path.isdir(_vol) and _vol not in folder_paths.get_folder_paths("upscale_models"):
        folder_paths.add_model_folder_path("upscale_models", _vol)

from .ghostai_krea2v2_nodes import NODE_CLASS_MAPPINGS as _n, NODE_DISPLAY_NAME_MAPPINGS as _nn
from .ghostai_krea2v2_gallery import NODE_CLASS_MAPPINGS as _g, NODE_DISPLAY_NAME_MAPPINGS as _gn
from .ghostai_krea2v2_workflow import NODE_CLASS_MAPPINGS as _w, NODE_DISPLAY_NAME_MAPPINGS as _wn
from .ghostai_krea2v2_upscale import NODE_CLASS_MAPPINGS as _u, NODE_DISPLAY_NAME_MAPPINGS as _un
from .ghostai_krea2v2_hair import NODE_CLASS_MAPPINGS as _h, NODE_DISPLAY_NAME_MAPPINGS as _hn
from .ghostai_krea2v2_skin import NODE_CLASS_MAPPINGS as _s, NODE_DISPLAY_NAME_MAPPINGS as _sn
from .ghostai_krea2v2_hands import NODE_CLASS_MAPPINGS as _d, NODE_DISPLAY_NAME_MAPPINGS as _dn
from .ghostai_krea2v2_redraw import NODE_CLASS_MAPPINGS as _r, NODE_DISPLAY_NAME_MAPPINGS as _rn
from .ghostai_krea2v2_up2x import NODE_CLASS_MAPPINGS as _x, NODE_DISPLAY_NAME_MAPPINGS as _xn
from .ghostai_krea2v2_fix import NODE_CLASS_MAPPINGS as _f, NODE_DISPLAY_NAME_MAPPINGS as _fn
from .ghostai_krea2v2_branches import NODE_CLASS_MAPPINGS as _b, NODE_DISPLAY_NAME_MAPPINGS as _bn
from . import ghostai_krea2v2_results  # noqa: F401  (the gallery's Earlier list: routes only)

NODE_CLASS_MAPPINGS = {**_n, **_g, **_w, **_u, **_h, **_s, **_r, **_d, **_x, **_f, **_b}
NODE_DISPLAY_NAME_MAPPINGS = {**_nn, **_gn, **_wn, **_un, **_hn, **_sn, **_rn, **_dn, **_xn, **_fn, **_bn}
WEB_DIRECTORY = "./web"
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
