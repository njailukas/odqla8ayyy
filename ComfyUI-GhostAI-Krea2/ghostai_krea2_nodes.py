"""GhostAI Krea2 nodes: everything the Krea2 Image Master needs beyond ComfyUI's own nodes.

  Photo          the reference photo, cropped to the render size
  Prompt Writer  a local vision model (Ollama) describes the photo; the looks filter removes the source woman's looks
  Prompt         your own words (Prompt to Image): trigger word + prompt + photo style, and the render size
  Depth Control  Depth Anything V2 depth map + the Krea2 depth-control LoRA, so pose and scene follow the photo
  Finish         the tested colour finish (a little less contrast and saturation)

Written for GhostAI on 2026-12-18 so the workflows use no other creator's nodes."""

import base64
import io
import json
import logging
import os
import uuid
import re
import threading
import urllib.error
import urllib.request

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageOps

import comfy.ldm.common_dit
import comfy.model_management
import comfy.patcher_extension
import comfy.sd
import comfy.utils
import folder_paths
import node_helpers
from comfy.weight_adapter.lora import LoRAAdapter

from .ghostai_krea2_text import ENHANCE_PROMPT, LOOKS_FILTER, STYLE, SYSTEM_PROMPT

log = logging.getLogger("GhostAI.Krea2")
CAT = "GhostAI/Krea2"

# ---------------------------------------------------------------------------------------------------------- sizes
# Krea2Realism is made for about 2 MP; every size is a multiple of 16
SIZES = {
    # the aspect picker (same choices as the GhostAI builders); about 2 MP, multiples of 32
    "3:4": (1248, 1664),        # the tested default
    "4:5": (1312, 1632),
    "2:3": (1184, 1760),
    "9:16": (1088, 1920),
    "1:1": (1440, 1440),
    # older names, so workflows saved before the picker still load
    "portrait": (1248, 1664),
    "square": (1440, 1440),
    "landscape": (1664, 1248),
    "story": (1088, 1920),
}
SIZE_KEYS = list(SIZES)


def _crop_to(image, w, h):
    """Scale and centre-crop an IMAGE batch to exactly w x h (lanczos)."""
    s = image[..., :3].clamp(0, 1).movedim(-1, 1)
    s = comfy.utils.common_upscale(s, w, h, "lanczos", "center")
    return s.movedim(1, -1).clamp(0, 1)


def _load_input(name):
    path = folder_paths.get_annotated_filepath(name)
    img = node_helpers.pillow(Image.open, path)
    img = node_helpers.pillow(ImageOps.exif_transpose, img).convert("RGB")
    return torch.from_numpy(np.asarray(img).astype(np.float32) / 255.0)[None,]


def _input_images():
    d = folder_paths.get_input_directory()
    files = [f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f))]
    return sorted(folder_paths.filter_files_content_types(files, ["image"]))


class GhostAIKrea2Photo:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": (_input_images(), {"tooltip": "The photo to recreate with your character (upload in the panel)."}),
            "size": (SIZE_KEYS, {"default": "3:4", "tooltip": "Aspect ratio, about 2 MP (Krea 2's sweet spot)."}),
        }}

    RETURN_TYPES = ("IMAGE", "IMAGE")
    RETURN_NAMES = ("photo", "cropped")
    FUNCTION = "run"
    CATEGORY = CAT
    DESCRIPTION = "Reference photo: the original (for the prompt writer) and a copy cropped to the render size."

    def run(self, image, size):
        img = _load_input(image)
        w, h = SIZES.get(size, SIZES["3:4"])
        return (img, _crop_to(img, w, h))

    @classmethod
    def IS_CHANGED(cls, image, size):
        p = folder_paths.get_annotated_filepath(image)
        return f"{os.path.getmtime(p)}-{os.path.getsize(p)}-{size}"

    @classmethod
    def VALIDATE_INPUTS(cls, image, size):
        if not folder_paths.exists_annotated_filepath(image):
            return f"Photo not found: {image}"
        return True


# ---------------------------------------------------------------------------------------------------- prompt writer
WRITERS = {
    # key: (Ollama model, max tokens). Both ramble or loop without a cap (the 30B once wrote 3,249 words), so 1,200.
    "fast": ("hf.co/mradermacher/Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated-GGUF:Q4_K_M", 1200),
    "best": ("hf.co/noctrex/Huihui-Qwen3-VL-30B-A3B-Instruct-abliterated-GGUF:Q4_K_M", 1200),
}
OLLAMA = os.environ.get("GHOSTAI_OLLAMA_URL", "http://127.0.0.1:11434")


def _jpeg_b64(image, max_side=1536):
    arr = np.clip(image[0].cpu().numpy() * 255.0, 0, 255).astype(np.uint8)
    pil = Image.fromarray(arr)
    pil.thumbnail((max_side, max_side), Image.LANCZOS)
    buf = io.BytesIO()
    pil.save(buf, "JPEG", quality=92)
    return base64.b64encode(buf.getvalue()).decode()


def _free_vram_for_ollama():
    """ComfyUI runs with smart memory on, so Krea 2 stays on the GPU between runs (about 15 s a render instead of 65 s
    with --disable-smart-memory, which reloads and re-patches the model every run). Ollama's prompt writer needs that
    room, so ComfyUI's models move to system RAM first; the next render moves them back in a few seconds.
    Only between nodes (on the prompt worker thread) or while nothing is rendering, never under a running sampler."""
    try:
        if "prompt_worker" not in threading.current_thread().name:
            from server import PromptServer
            running, _ = PromptServer.instance.prompt_queue.get_current_queue()
            if running:
                return   # a render is running: Ollama shares the GPU (or spills to RAM) rather than break it
        comfy.model_management.unload_all_models()
        comfy.model_management.soft_empty_cache()
    except Exception as e:  # never block the writer
        log.warning("could not free VRAM for Ollama: %s", e)


def _ask_ollama(model, system, user, image_b64, max_tokens, seed, timeout=600, temperature=0.45):
    _free_vram_for_ollama()
    msg = {"role": "user", "content": user}
    if image_b64:
        msg["images"] = [image_b64]
    body = {
        "model": model, "stream": False, "keep_alive": 0,  # free the GPU for Krea2 right after
        "messages": [{"role": "system", "content": system}, msg],
        "options": {"temperature": temperature, "top_p": 0.95, "num_predict": int(max_tokens), "seed": int(seed),
                    "num_ctx": 16384},
    }
    req = urllib.request.Request(f"{OLLAMA}/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:300]
        if e.code == 404:
            raise RuntimeError(f"The prompt writer model isn't installed in Ollama: {model}. Run the setup script "
                               f"or: ollama pull {model}") from e
        raise RuntimeError(f"Ollama error {e.code}: {msg}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Can't reach Ollama at {OLLAMA} (is it running? the setup script starts it): {e}") from e
    return (out.get("message") or {}).get("content", "")


def enhance_prompt(idea, writer="best", seed=0):
    """A short idea -> a full Krea 2 photo description (text only). The trigger word is added later by the Prompt node."""
    idea = (idea or "").strip()
    if not idea:
        raise ValueError("Type a prompt first, then Enhance.")
    model = WRITERS.get(writer, WRITERS["best"])[0]
    raw = _ask_ollama(model, ENHANCE_PROMPT, f"Idea: {idea}", None, 700, seed, temperature=0.6)
    text = re.sub(r"(?s)<think>.*?</think>", "", raw or "").strip().strip('"').strip()
    text = re.sub(r"^(?:here(?:'s| is)[^:\n]*:|prompt:|description:)\s*", "", text, flags=re.IGNORECASE).strip()
    if not text:
        raise RuntimeError("The prompt writer returned nothing. Try again.")
    return friend_shot_fix(text)


_SELFIE_BITS = re.compile(r"arm[’']?s[- ]length|outstretched arm|front[- ]camera|selfie|held (?:out|up) (?:in front|toward)|above her head|from above", re.I)


def friend_shot_fix(text):
    """When a friend takes the photo, drop any clause that turns it back into a selfie (the model draws the arm)."""
    if not re.search(r"\bfriend (?:took|takes|is taking|snaps|snapped)\b|\bby (?:a|her) friend\b", text, re.I):
        return text
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if not _SELFIE_BITS.search(sent):
            out.append(sent)
            continue
        kept = ", ".join(c for c in re.split(r",\s*", sent) if not _SELFIE_BITS.search(c)).strip()
        if kept:
            out.append(kept if kept[-1] in ".!?" else kept + ".")
    return " ".join(out)


def looks_filter(text, trigger):
    """The caption minus the source woman's looks, starting with '<trigger>,' on its own line."""
    text = re.sub(r"(?s)<think>.*?</think>", "", text or "").strip()
    for _, pat, rep, count in LOOKS_FILTER:
        text = re.sub(pat, rep, text, count=count, flags=re.IGNORECASE)
    text = text.strip()
    t = (trigger or "").strip().rstrip(",")
    if t and not re.match(rf"\s*{re.escape(t)}\b", text, re.IGNORECASE):
        text = f"{t},\n{text}"
    return text


class GhostAIKrea2PromptWriter:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "photo": ("IMAGE",),
            "trigger": ("STRING", {"default": "M1ra", "tooltip": "Your character LoRA's trigger word."}),
            "writer": (list(WRITERS), {"default": "fast", "tooltip": "fast: Qwen2.5-VL 7B, ~30 s. best: Qwen3-VL 30B, "
                                       "~60 s, follows clothes, room and light more closely."}),
            "style": ("STRING", {"default": STYLE, "multiline": True, "tooltip": "Added to the end of every prompt."}),
            "instructions": ("STRING", {"default": SYSTEM_PROMPT, "multiline": True,
                                        "tooltip": "What the prompt writer is told to do."}),
            "seed": ("INT", {"default": 0, "min": 0, "max": 2**31 - 1,
                             "tooltip": "Same photo and seed: the caption is reused (no wait). Change it for a new caption."}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("prompt",)
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = CAT
    DESCRIPTION = "A local vision model describes the photo (pose, clothes, room, light); the looks filter removes the " \
                  "source woman's hair, eyes, skin and body shape so your character LoRA decides those."

    def run(self, photo, trigger, writer, style, instructions, seed):
        model, max_tokens = WRITERS.get(writer, WRITERS["fast"])
        t = (trigger or "").strip().rstrip(",")
        user = f'Start every prompt with the trigger word: "{t}, "' if t else "Describe the photo."
        raw = _ask_ollama(model, instructions, user, _jpeg_b64(photo), max_tokens, seed)
        if not raw.strip():
            raise RuntimeError("The prompt writer returned nothing. Try again, or switch writer.")
        prompt = looks_filter(raw, t)
        if (style or "").strip():
            prompt = f"{prompt} {style.strip()}"
        return {"ui": {"gx_prompt": [prompt]}, "result": (prompt,)}


class GhostAIKrea2Prompt:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "trigger": ("STRING", {"default": "M1ra"}),
            "prompt": ("STRING", {"default": "a young woman sitting at a sunny cafe table with an iced coffee, white "
                                  "sundress, candid phone photo", "multiline": True}),
            "style": ("STRING", {"default": STYLE, "multiline": True}),
            "size": (SIZE_KEYS, {"default": "3:4"}),
        }, "optional": {
            "enhancer": ("STRING", {"forceInput": True, "tooltip": "Which local model the Enhance button uses: connect "
                         "the GhostAI Krea2 Prompt Model node and pick it there."}),
        }}

    RETURN_TYPES = ("STRING", "INT", "INT", "STRING")
    RETURN_NAMES = ("prompt", "width", "height", "name")
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = CAT
    DESCRIPTION = "Prompt to Image: '<trigger>,' + your prompt + the photo style, the render size, and the trigger word as the file name."

    def run(self, trigger, prompt, style, size, enhancer="best"):
        t = (trigger or "").strip().rstrip(",")
        body = (prompt or "").strip()
        if t and not re.match(rf"\s*{re.escape(t)}\b", body, re.IGNORECASE):
            body = f"{t}, {body}"
        if (style or "").strip():
            body = f"{body} {style.strip()}"
        w, h = SIZES.get(size, SIZES["3:4"])
        return {"ui": {"gx_prompt": [body]}, "result": (body, w, h, t or "Ghost")}


# ---------------------------------------------------------------------------------------------------- depth control
DEPTH_MODELS = {
    # Large: what Image Master 3.0 was tested with (licence CC-BY-NC-4.0: personal / non-commercial use).
    # Small: Apache-2.0, fine to ship in a paid product; a little less detail.
    "large": "depth-anything/Depth-Anything-V2-Large-hf",
    "small": "depth-anything/Depth-Anything-V2-Small-hf",
}
CONTROL_KEY = "ghostai_krea2_depth"
_depth_cache = {}


def _depth_dir():
    try:
        paths = folder_paths.get_folder_paths("depth_anything")
        if paths:
            return paths[0]
    except Exception:
        pass
    return os.path.join(folder_paths.models_dir, "depth_anything")


def _depth_source(which):
    """The model's own folder in models/depth_anything if it's there (config + weights), else its Hugging Face name."""
    repo = DEPTH_MODELS.get(which, DEPTH_MODELS["small"])
    for d in folder_paths.get_folder_paths("depth_anything"):
        p = os.path.join(d, repo.split("/")[-1])
        if os.path.isfile(os.path.join(p, "model.safetensors")) and os.path.isfile(os.path.join(p, "config.json")):
            return p
    return repo


def depth_map(image, which="large"):
    """Relative depth (near = bright) as a grey IMAGE the size of the input."""
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    repo = _depth_source(which)
    if repo not in _depth_cache:
        d = _depth_dir()
        os.makedirs(d, exist_ok=True)
        proc = AutoImageProcessor.from_pretrained(repo, cache_dir=d)
        net = AutoModelForDepthEstimation.from_pretrained(repo, cache_dir=d).eval()
        _depth_cache.clear()
        _depth_cache[repo] = (proc, net)
    proc, net = _depth_cache[repo]
    dev = comfy.model_management.get_torch_device()
    net.to(dev)
    out = []
    try:
        for img in image:
            arr = np.clip(img.cpu().numpy() * 255.0, 0, 255).astype(np.uint8)
            inp = proc(images=Image.fromarray(arr), return_tensors="pt").to(dev)
            with torch.no_grad():
                d = net(**inp).predicted_depth  # [1, h, w]
            d = F.interpolate(d[:, None].float(), size=img.shape[:2], mode="bicubic", align_corners=False)[0, 0]
            d = (d - d.min()) / (d.max() - d.min()).clamp_min(1e-6)
            out.append(d.clamp(0, 1).cpu()[..., None].repeat(1, 1, 3))
    finally:
        net.to("cpu")
        comfy.model_management.soft_empty_cache()
    return torch.stack(out)


def _lora_patches(sd, model_patcher, strength):
    """The control LoRA's transformer-block weights as ComfyUI LoRA patches."""
    patches, model_sd = {}, model_patcher.model.state_dict()
    for k in sd:
        for down_s, up_s in ((".lora_A.weight", ".lora_B.weight"), (".lora_down.weight", ".lora_up.weight"),
                             (".lora_A", ".lora_B"), (".A", ".B")):
            if not k.endswith(down_s):
                continue
            base = k[: -len(down_s)]
            up_k = base + up_s
            if up_k not in sd:
                continue
            name = base
            for pre in ("model.diffusion_model.", "diffusion_model.", "transformer.", "model."):
                name = name[len(pre):] if name.startswith(pre) else name
            if not name.startswith("blocks."):
                continue
            target = f"diffusion_model.{name}.weight"
            w = model_sd.get(target)
            if w is None or w.ndim != 2:
                continue
            down, up = sd[k], sd[up_k]
            if not (up.shape[0] == w.shape[0] and down.shape[1] == w.shape[1]):
                down, up = down.t().contiguous(), up.t().contiguous()
                if not (up.shape[0] == w.shape[0] and down.shape[1] == w.shape[1]):
                    continue
            alpha = None
            for a in (".alpha", ".network_alpha", ".scale"):
                if base + a in sd:
                    alpha = float(sd[base + a].reshape(-1)[0])
                    break
            patches[target] = LoRAAdapter({k, up_k}, (up, down, alpha if alpha is not None else down.shape[0],
                                                       None, None, None))
            break
    return model_patcher.add_patches(patches, strength_patch=strength, strength_model=1.0) if patches else []


def _control_weight(sd, first):
    """The extra input columns the depth LoRA adds to Krea2's first projection (control half of first.weight)."""
    out_f, in_f = first.weight.shape
    for k, v in sd.items():
        if (k.endswith("first.weight") or k.endswith("img_in.weight")) and v.ndim == 2 and \
                v.shape[0] == out_f and v.shape[1] == 2 * in_f:
            return v[:, in_f:].contiguous()
    raise RuntimeError("This LoRA has no Krea2 depth-control input weights (pick the depth control LoRA).")


def _control_wrapper(weight, late=1.0):
    """late: the map's volume from the third step on (the first two set the pose, the later ones her body)."""
    def wrapper(executor, *args, **kwargs):
        opts = kwargs.get("transformer_options")
        if opts is None:
            opts = next((a for a in reversed(args) if isinstance(a, dict)), {})
        latent = opts.get(CONTROL_KEY)
        dm = executor.class_obj
        if latent is None:
            return executor(*args, **kwargs)
        x = args[0]
        if x.ndim == 5:
            x4 = x.reshape(x.shape[0] * x.shape[2], x.shape[1], x.shape[3], x.shape[4])
        else:
            x4 = x
        c = comfy.utils.repeat_to_batch_size(latent, x4.shape[0]).to(x4.device, x4.dtype)
        if c.shape[-2:] != x4.shape[-2:]:
            c = comfy.utils.common_upscale(c, x4.shape[-1], x4.shape[-2], "bilinear", "disabled")
        p = dm.patch
        c = comfy.ldm.common_dit.pad_to_patch_size(c, (p, p))
        b, ch, hh, ww = c.shape
        tokens = c.reshape(b, ch, hh // p, p, ww // p, p).permute(0, 2, 4, 1, 3, 5).reshape(b, (hh // p) * (ww // p), ch * p * p)
        wc = comfy.model_management.cast_to_device(weight, x4.device, x4.dtype)
        extra = F.linear(tokens, wc)
        if late != 1.0:
            now, plan = opts.get("sigmas"), opts.get("sample_sigmas")
            if now is not None and plan is not None and len(plan) > 2 and float(now.max()) < float(plan[1]) * 0.9999:
                extra = extra * late

        def hook(_m, _inp, out):
            n = extra.shape[1]
            if out.shape[1] == n:
                return out + extra
            return torch.cat([out[:, :n] + extra, out[:, n:]], dim=1)  # reference tokens follow: leave them

        h = dm.first.register_forward_hook(hook)
        try:
            return executor(*args, **kwargs)
        finally:
            h.remove()
    return wrapper


class GhostAIKrea2Depth:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL",),
            "vae": ("VAE",),
            "photo": ("IMAGE", {"tooltip": "The cropped reference photo."}),
            "strength": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 2.0, "step": 0.05,
                                   "tooltip": "How strongly the depth-control LoRA follows the photo (0.5 tested)."}),
            "control_lora": (folder_paths.get_filename_list("loras"), {"default": "depth-control-lora.safetensors"}),
            "depth_model": (list(DEPTH_MODELS), {"default": "large", "tooltip": "large: tested, non-commercial "
                            "licence. small: Apache-2.0 (fine for a paid product)."}),
        }}

    RETURN_TYPES = ("MODEL", "IMAGE")
    RETURN_NAMES = ("model", "depth_map")
    FUNCTION = "run"
    CATEGORY = CAT
    DESCRIPTION = "Depth map of the photo + the Krea2 depth-control LoRA: pose, framing and room follow the photo."

    def run(self, model, vae, photo, strength, control_lora, depth_model):
        depth = depth_map(photo, depth_model)
        return (follow_depth(model, vae, depth, strength, control_lora), depth)


def follow_depth(model, vae, depth, strength, control_lora, size=None, gain=1.0, late=1.0):
    """The model with the depth-control LoRA on it, following this depth map (strength 0 = the model as it was)."""
    if strength == 0:
        return model
    sd = comfy.utils.load_torch_file(folder_paths.get_full_path_or_raise("loras", control_lora), safe_load=True)
    m = model.clone()
    first = m.get_model_object("diffusion_model.first")
    weight = _control_weight(sd, first) * gain
    hit = _lora_patches(sd, m, strength)
    if not hit:
        raise RuntimeError("The depth-control LoRA didn't match this model (it's made for Krea 2).")
    log.info("ControlNet: %d layers, strength %.2f, map at %s", len(hit), strength, size or "full size")
    if size:   # (width, height) of the photo being sampled: shrink the map itself, not its latent
        depth = comfy.utils.common_upscale(depth.movedim(-1, 1), size[0], size[1], "area", "disabled").movedim(1, -1)
    # grey, stretched to the full 0-1 range, then into Krea2's latent space
    g = (depth[..., :3] * torch.tensor([0.299, 0.587, 0.114])).sum(-1, keepdim=True)
    g = (g - g.amin(dim=(1, 2, 3), keepdim=True)) / (g.amax(dim=(1, 2, 3), keepdim=True) -
                                                      g.amin(dim=(1, 2, 3), keepdim=True)).clamp_min(1e-6)
    lat = _krea_latent(m, vae.encode(g.repeat(1, 1, 1, 3)))
    m.model_options.setdefault("transformer_options", {})[CONTROL_KEY] = lat
    m.add_wrapper_with_key(comfy.patcher_extension.WrappersMP.DIFFUSION_MODEL, CONTROL_KEY, _control_wrapper(weight, late))
    return m


CONTROL_TYPE = "GHOSTAI_KREA2_CONTROL"
# IOR v3 decides the composition in its first steps, and the depth LoRA (made for Krea 2 Raw) is too quiet there: with
# the map at 1.0 the words, or a second copy of her, won in half the photos; at 1.6 in 1 of 12; at 2.2 in 0 of 12
# (12-25 test, 6 seeds, match with the pose photo's depth 0.93). 3.0 follows too but gives nothing extra.
CONTROL_GAIN = 2.2
# From step 3 on the map is quieter, so her own body fills it in (0.35 lost crossed legs and hands, 12-26).
CONTROL_LATE = 0.7

def _krea_latent(model, lat):
    """A VAE latent in the space Krea 2 samples in, [B,C,H,W]."""
    if lat.ndim == 5 and lat.shape[2] == 1:
        lat = lat[:, :, 0]
    if getattr(model.get_model_object("latent_format"), "latent_dimensions", 2) == 3:
        return model.model.process_latent_in(lat[:, :, None])[:, :, 0]
    return model.model.process_latent_in(lat)


def _lora_or_stop(name, where):
    f = folder_paths.get_full_path("loras", name)
    if not f:
        raise ValueError(f"ControlNet needs the file {name} in models/loras. Get it from {where}, or switch the panel "
                         "back to Text to image.")
    return f


class GhostAIKrea2SameLoras:
    """Puts every LoRA that is on one Krea 2 model on another one too, at the same strength: the panel's LoRA picker sets one
    loader, and the model that draws the skin follows it."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL", {"tooltip": "The model that draws the second half (normal Krea 2)."}),
            "like": ("MODEL", {"tooltip": "The photo model with her LoRA on it: its LoRAs are copied."})}}

    RETURN_TYPES = ("MODEL",)
    FUNCTION = "run"
    CATEGORY = CAT
    DESCRIPTION = "Copies her LoRA (and any other LoRA on the photo model) to the second model."

    def run(self, model, like):
        m, own = model.clone(), model.model_state_dict()
        found = {k: list(v) for k, v in like.patches.items() if k in own}
        if like.patches and not found:
            raise ValueError("The two models in the Render box don't fit together: both have to be Krea 2 models.")
        for k, v in found.items():
            m.patches[k] = m.patches.get(k, []) + v
        m.patches_uuid = uuid.uuid4()
        return (m,)


class GhostAIKrea2Control:
    """ControlNet for the character workflow: does nothing in Text to image. In ControlNet the pose photo's depth map, with its
    person reshaped to the character's build, sets the pose and the place."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL",),
            "vae": ("VAE",),
            "control": (CONTROL_TYPE, {"tooltip": "From the panel: the pose photo's depth map (nothing in Text to image)."}),
            "control_lora": ("STRING", {"default": "depth-control-lora.safetensors", "tooltip": "The Krea 2 depth-control LoRA, in models/loras."}),
        }, "optional": {
            "latent": ("LATENT", {"tooltip": "The canvas this part starts from: the map is made at its size."}),
            "prompt": ("CONDITIONING", {"tooltip": "Her prompt: passes through."}),
            "colour_model": ("MODEL", {"tooltip": "Text to image starts with this one (normal Krea 2): clean whites, deep blues. "
                                                  "Not in ControlNet: it breaks the pose."})}}

    # model: the first 3 steps (with the map in ControlNet). after: the 4th step, never with the map
    RETURN_TYPES = ("MODEL", "CONDITIONING", "MODEL")
    RETURN_NAMES = ("model", "prompt", "after")
    FUNCTION = "run"
    CATEGORY = CAT
    DESCRIPTION = "ControlNet: her pose follows the photo picked in the panel. Text to image: normal Krea 2 starts the photo, for its colours."

    def run(self, model, vae, control, control_lora, latent=None, prompt=None, colour_model=None):
        if not control or control["strength"] <= 0:   # 12-26: the starting model decides the colours; IOR v3 leans yellow
            start = model if colour_model is None or control else colour_model
            return (start, prompt, start)
        if prompt is None:
            raise ValueError("ControlNet was updated: this is the older workflow. Open \"Ghost Krea2 Image Master\" again from "
                             "the Workflows list on the left.")
        size = (latent["samples"].shape[-1] * 8, latent["samples"].shape[-2] * 8) if latent is not None else None
        _lora_or_stop(control_lora, "huggingface.co/Patil/Krea-2-depth-controlnet")
        return (follow_depth(model, vae, control["depth"], 1.0, control_lora, size, CONTROL_GAIN * control["strength"], CONTROL_LATE), prompt, model)


# ---------------------------------------------------------------------------------------------------------- finish
def _blur(x, sigma):
    """Gaussian blur of a [B,H,W,C] image (separable, reflect padding)."""
    r = max(1, int(sigma * 3))
    k = torch.exp(-(torch.arange(-r, r + 1, device=x.device, dtype=x.dtype) ** 2) / (2 * sigma * sigma))
    k = k / k.sum()
    c = x.shape[-1]
    y = x.movedim(-1, 1)
    y = F.pad(y, (r, r, 0, 0), mode="reflect")
    y = F.conv2d(y, k.view(1, 1, 1, -1).repeat(c, 1, 1, 1), groups=c)
    y = F.pad(y, (0, 0, r, r), mode="reflect")
    y = F.conv2d(y, k.view(1, 1, -1, 1).repeat(c, 1, 1, 1), groups=c)
    return y.movedim(1, -1)


def _luma(x):
    return (x * torch.tensor([0.2126, 0.7152, 0.0722], device=x.device, dtype=x.dtype)).sum(-1, keepdim=True)


def iphone_finish(x, amount=1.0):
    """The look of an iPhone photo straight from the camera app: Smart HDR (lifted shadows, held highlights), a gentle
    S-curve, vibrance (dull colours come up, skin and already-strong colours barely move), local contrast and the
    crisp small-detail sharpening phones apply. amount 0 = unchanged."""
    if amount <= 0:
        return x
    a = float(amount)
    x = x.clamp(0, 1)
    h, w = x.shape[1], x.shape[2]
    y = _luma(x)
    # 1) Smart HDR: lift shadows, hold highlights (on a blurred luma so it is local, not flat)
    base = _blur(y, max(2.0, min(h, w) / 60))
    gain = 1 + a * (0.22 * (1 - base) ** 3 - 0.10 * base ** 4)
    x = (x * gain).clamp(0, 1)
    # 2) gentle S-curve around mid-grey
    t = 0.10 * a
    x = (x + t * (x - 0.5) * (1 - (2 * x - 1).abs())).clamp(0, 1)
    # 3) vibrance: boost low-saturation pixels more; protect skin-ish hues (r > g > b)
    mx, mn = x.amax(-1, keepdim=True), x.amin(-1, keepdim=True)
    sat = (mx - mn) / mx.clamp_min(1e-4)
    skin = ((x[..., :1] > x[..., 1:2]) & (x[..., 1:2] > x[..., 2:3])).to(x.dtype)
    boost = 0.36 * a * (1 - sat) * (1 - 0.6 * skin)
    lum = _luma(x)
    x = (lum + (x - lum) * (1 + boost)).clamp(0, 1)
    # 4) local contrast ("clarity"), then fine sharpening of small detail
    y = _luma(x)
    x = x + 0.18 * a * (y - _blur(y, max(4.0, min(h, w) / 120)))
    y = _luma(x)
    x = x + 0.45 * a * (y - _blur(y, 1.0))
    return x.clamp(0, 1)


def clean_finish(x, amount=1.0):
    """Clean, natural phone-photo finish (the opposite of vivid): takes the edge off the render's crispness, lifts
    the blacks, rolls off the whites, 8% less contrast, 10% less saturation, a touch warmer. No sharpening.
    Tested 2026-12-19 with the smartphone slider at 1.5: closest to real Instagram phone photos. amount 0 = unchanged."""
    if amount <= 0:
        return x
    a = float(amount)
    x = x.clamp(0, 1)
    x = x + 0.35 * a * (_blur(x, 0.8) - x)
    x = 0.035 * a + x * (1 - 0.055 * a)
    m = x.mean(dim=(1, 2, 3), keepdim=True)
    x = m + (x - m) * (1 - 0.08 * a)
    l = x.mean(-1, keepdim=True)
    x = l + (x - l) * (1 - 0.10 * a)
    x = x * torch.tensor([1 + .025 * a, 1 + .008 * a, 1 - .02 * a], device=x.device, dtype=x.dtype)
    return x.clamp(0, 1)


def vivid_finish(x, amount=1.0):
    """Richer colour for Fusion renders, like the iPhone's Vibrant style: sets a true black and white point (Krea
    renders tend to be a little hazy), a touch of Smart HDR in the shadows, a gentle S-curve and vibrance that lifts
    dull colours while leaving skin almost alone. No sharpening (the workflow sharpens already). amount 0 = unchanged."""
    if amount <= 0:
        return x
    a = float(amount)
    x = x.clamp(0, 1)
    h, w = x.shape[1], x.shape[2]
    out = []
    for img in x:  # per image: levels depend on the picture
        y = _luma(img[None])[0, ..., 0].flatten()
        if y.numel() > 4_000_000:
            y = y[:: (y.numel() // 4_000_000) + 1]
        lo = float(torch.quantile(y.float(), 0.004)); hi = float(torch.quantile(y.float(), 0.998))
        lo = min(max(lo, 0.0), 0.08); hi = max(min(hi, 1.0), 0.88)
        lo_t, hi_t = lo * 0.85 * a, 1 - (1 - hi) * 0.85 * a
        out.append(((img - lo_t) / max(hi_t - lo_t, 1e-3)).clamp(0, 1))
    x = torch.stack(out)
    # touch of Smart HDR: lift the deepest shadows locally so the new black point doesn't crush faces
    base = _blur(_luma(x), max(2.0, min(h, w) / 60))
    x = (x * (1 + a * 0.12 * (1 - base) ** 4)).clamp(0, 1)
    # gentle S-curve
    t = 0.12 * a
    x = (x + t * (x - 0.5) * (1 - (2 * x - 1).abs())).clamp(0, 1)
    # vibrance: dull colours come up most, skin tones barely
    mx, mn = x.amax(-1, keepdim=True), x.amin(-1, keepdim=True)
    sat = (mx - mn) / mx.clamp_min(1e-4)
    skin = ((x[..., :1] > x[..., 1:2]) & (x[..., 1:2] > x[..., 2:3])).to(x.dtype)
    boost = a * (0.42 * (1 - sat) * (1 - 0.65 * skin) + 0.05)
    lum = _luma(x)
    return (lum + (x - lum) * (1 + boost)).clamp(0, 1)


class GhostAIKrea2Finish:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "look": (["clean", "vivid", "iphone", "natural", "off"], {"default": "clean", "tooltip": "clean: soft, natural phone photo (lifted blacks, gentle contrast, slightly muted and warm, no sharpening). vivid: richer colour (true blacks, "
                     "less haze, dull colours lifted, skin left alone), no sharpening. iphone: Smart HDR, vibrance and crisp "
                     "detail. natural: 17% less saturation. off: the render as it is."}),
            "amount": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.05}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = CAT
    DESCRIPTION = "iPhone finish: Smart HDR shadows and highlights, a gentle S-curve, vibrance and crisp detail."

    def run(self, image, look, amount):
        if look == "off":
            return (image,)
        if look == "clean":
            return (clean_finish(image[..., :3], amount),)
        if look == "vivid":
            return (vivid_finish(image[..., :3], amount),)
        if look == "natural":  # the slider creator's correction: saturation -17 x amount, nothing else
            x = image[..., :3].clamp(0, 1)
            light = (x.amax(-1, keepdim=True) + x.amin(-1, keepdim=True)) / 2
            return ((light + (1 - 0.17 * amount) * (x - light)).clamp(0, 1),)
        return (iphone_finish(image[..., :3], amount),)



# ------------------------------------------------------------------------------------------------- layer LoRA
LAYER_SETS = {
    # Krea 2 = 28 transformer blocks + text-fusion blocks. The smartphone slider's blotchy texture lives in blocks
    # 14-27; its phone-photo look (light, exposure, framing) mostly in blocks 0-13. Tested 2026-12-18.
    "early (clean)": lambda b: b is None or b < 14,
    "all": lambda b: True,
    "late": lambda b: b is not None and b >= 14,
}
_lora_cache = {}


def _block_of(key):
    if "txtfusion" in key:
        return None
    m = re.search(r"(?:^|\.)blocks\.(\d+)\.", key)
    return int(m.group(1)) if m else None


class GhostAIKrea2LoraLayers:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL",),
            "lora_name": (folder_paths.get_filename_list("loras"),),
            "strength": ("FLOAT", {"default": 2.5, "min": -5.0, "max": 5.0, "step": 0.05}),
            "layers": (list(LAYER_SETS), {"default": "early (clean)", "tooltip": "early (clean): only Krea 2's first 14 "
                       "blocks + text blocks, so the smartphone look comes through without the blotchy texture."}),
        }}

    RETURN_TYPES = ("MODEL",)
    FUNCTION = "run"
    CATEGORY = CAT
    DESCRIPTION = "Load a LoRA on chosen Krea 2 layers. For the smartphone slider: early layers at 2.5 = phone look, clean surfaces."

    def run(self, model, lora_name, strength, layers):
        if strength == 0:
            return (model,)
        path = folder_paths.get_full_path_or_raise("loras", lora_name)
        sd = _lora_cache.get(path)
        if sd is None:
            sd = comfy.utils.load_torch_file(path, safe_load=True)
            _lora_cache.clear()
            _lora_cache[path] = sd
        keep = LAYER_SETS.get(layers, LAYER_SETS["all"])
        part = {k: v for k, v in sd.items() if keep(_block_of(k))}
        m, _ = comfy.sd.load_lora_for_models(model, None, part, strength, 0)
        return (m,)


# ---------------------------------------------------------------------------------------------------- Enhance route
try:
    import asyncio
    from aiohttp import web
    from server import PromptServer

    @PromptServer.instance.routes.post("/ghostai_krea2/enhance")
    async def _enhance_route(request):
        try:
            d = await request.json()
            text = await asyncio.get_running_loop().run_in_executor(
                None, enhance_prompt, d.get("prompt", ""), d.get("writer", "best"), int(d.get("seed", 0)))
            return web.json_response({"prompt": text})
        except Exception as e:  # shown in the panel
            log.warning("enhance failed: %s", e)
            return web.json_response({"error": str(e)}, status=400)
except Exception as e:  # pragma: no cover
    log.warning("Enhance route not registered: %s", e)


# The Enhance button's model, picked in a plain ComfyUI dropdown (the Prompt panel only has the button)
ENHANCE_MODELS = {"Qwen3-VL 30B · best detail": "best", "Qwen2.5-VL 7B · faster": "fast"}


class GhostAIKrea2PromptModel:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": (list(ENHANCE_MODELS), {"default": "Qwen3-VL 30B · best detail",
            "tooltip": "The local model the Enhance prompt button uses. 30B: richest detail, the first use loads it "
                       "(up to a minute), then a few seconds. 7B: quicker, simpler descriptions."})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("enhancer",)
    FUNCTION = "run"
    CATEGORY = CAT
    DESCRIPTION = "Picks the local model the Prompt panel's Enhance prompt button uses (connect it to the Prompt node)."

    def run(self, model):
        return (ENHANCE_MODELS.get(model, "best"),)


# ------------------------------------------------------------------------------------------- scene (Famegrid T2I)
SCENE_LEAD = "candid photo of"   # 2026-12-24: character only, no Famegrid
SCENE_STYLE = "believable skin texture, everyday social media photo"
PERSON = re.compile(r"^((?:a|an)\s+(?:[\w'-]+\s+){0,3}?(?:woman|man|girl|guy|boy|lady))\b[\s,]*(.*)$", re.IGNORECASE | re.DOTALL)
NOUN = re.compile(r"\b(woman|man|girl|guy|boy|lady)\b", re.IGNORECASE)


def _clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip().strip(",. ")


def _with_pose(text, pose):
    """No character: the pose goes right after the person (tested 2026-12-23: pose words first = 10/10 front-facing
    when asked, 3/10 when they came last)."""
    if not pose:
        return text
    first, sep, rest = text.partition(",")
    if sep and NOUN.search(first):
        return f"{first.strip()}, {pose}, {rest.strip()}"
    m = PERSON.match(text)
    if m:
        return ", ".join(x for x in (m.group(1), pose, m.group(2).strip(" ,")) if x)
    return f"{pose}, {text}" if text else pose


# ---- the character's look, read from her photos (optional): Krea 2's own text encoder (Qwen3-VL 4B) is a vision
# model, so it can look at her and write the hair and build words. The photos are only read, never used as an image.
# Tested 2026-12-23 on a character sheet: a free short description gets the hair length right from every view
# ("long ... past the shoulders"); a fill-in form made it guess (chin from the back, waist from the full body).
ASK_HAIR = ("Describe only this person's hair in at most ten words: its length, texture, colour and how it is worn, "
            "for example 'long straight black hair worn loose'.")
ASK_BUILD = "What is this person's build? Answer with one word: petite, slim, athletic, average, curvy or plus-size."
ASK_GLASSES = "Is this person wearing glasses? Answer yes or no."
LENGTHS = [(r"waist|very long|hip", 5, "very long"), (r"\blong\b|past (?:her |the )?shoulders|below (?:her |the )?shoulders|mid-back|chest", 4, "long"),
           (r"medium|mid-length|shoulder", 3, "shoulder-length"), (r"chin|\bbob\b|\bshort\b|pixie|buzz|cropped", 1, "short")]
TEXTURES = ["straight", "wavy", "curly", "coily", "kinky", "frizzy"]
COLOURS = ["platinum blonde", "strawberry blonde", "dirty blonde", "honey blonde", "ash blonde", "light brown", "dark brown",
           "chestnut brown", "jet black", "blonde", "blond", "brunette", "brown", "black", "auburn", "ginger", "copper", "red",
           "grey", "gray", "silver", "white", "pink", "blue", "purple", "green", "dark"]
WORN = [(r"ponytail", "in a ponytail"), (r"\bbun\b", "in a bun"), (r"braid", "in a braid"), (r"half[- ]up", "half up"),
        (r"\bloose\b|\bdown\b", "worn loose")]
BUILDS = ["plus-size", "petite", "slim", "athletic", "curvy"]   # "average" = leave the body box empty
_look_cache = {}


def _ask_image(clip, image, ask, max_length=40):
    try:
        tokens = clip.tokenize(ask, image=image, min_length=1)
    except TypeError:   # older ComfyUI
        tokens = clip.tokenize(ask, image=image)
    text = clip.decode(clip.generate(tokens, do_sample=False, max_length=max_length))
    return text.split("</think>")[-1].strip().strip(".").lower()


def _hair_parts(text):
    length = max(((r, ph) for pat, r, ph in LENGTHS if re.search(pat, text)), default=(0, ""))
    texture = next((t for t in TEXTURES if t in text), "")
    colour = next((c for c in COLOURS if re.search(rf"\b{c}\b", text)), "").replace("blond", "blonde").replace("blondee", "blonde")
    worn = next((w for pat, w in WORN if re.search(pat, text)), "")
    bangs = "with bangs" if re.search(r"bangs|fringe", text) else ""
    return length, texture, colour, worn, bangs


def read_look(clip, front="", back="", full_body=""):
    """Her hair and build in words from up to three photos (all optional): each photo is asked for her hair; the
    back photo has the last word on length (hair can hide behind her shoulders in front views), the front on colour,
    fringe and glasses, the full body on build. The photos are only read, never used as an image."""
    views = {k: v for k, v in (("front", front), ("back", back), ("full_body", full_body)) if v}
    if not views:
        return "", ""
    key = tuple(sorted((k, v, os.path.getmtime(folder_paths.get_annotated_filepath(v))) for k, v in views.items()))
    if key in _look_cache:
        return _look_cache[key]
    hair, imgs = {}, {}
    for k, v in views.items():
        img = _load_input(v)
        sc = 1024 / max(img.shape[1], img.shape[2])
        if sc < 1:   # the reader sees about 1 MP; smaller is faster
            img = comfy.utils.common_upscale(img.movedim(-1, 1), int(img.shape[2] * sc), int(img.shape[1] * sc), "area", "disabled").movedim(1, -1)
        imgs[k] = img
        hair[k] = _hair_parts(_ask_image(clip, img, ASK_HAIR))
        log.info("look read from the %s photo: %s", k, hair[k])
    order = lambda *ks: [hair[k] for k in ks if k in hair]
    by_len = [h for h in order("back") if h[0][0]] or sorted(order("front", "full_body"), key=lambda h: -h[0][0])
    length = by_len[0][0][1] if by_len else ""
    pick = lambda i, *ks: next((h[i] for h in order(*ks) if h[i]), "")
    texture, colour = pick(1, "back", "front", "full_body"), pick(2, "front", "back", "full_body")
    worn, bangs = pick(3, "back", "front", "full_body"), pick(4, "front")
    words = " ".join(x for x in (length, texture, colour) if x)
    out = f"{words} hair" if words else ""
    out = " ".join(x for x in (out, bangs if out else "", worn if out else "") if x)
    g = "front" if "front" in imgs else next(iter(imgs))
    if "yes" in _ask_image(clip, imgs[g], ASK_GLASSES, 8):
        out = f"{out}, glasses" if out else "glasses"
    b = "full_body" if "full_body" in imgs else g
    build = _ask_image(clip, imgs[b], ASK_BUILD, 8)
    shape = next((("an " if x[0] in "aeiou" else "a ") + f"{x} build" for x in BUILDS if x in build), "")
    log.info("look from the photos: %r, %r", out, shape)
    _look_cache.clear()
    _look_cache[key] = (out, shape)
    return out, shape


# ---- ControlNet: the pose photo in words. The depth map holds only shapes, so the outfit, the place and the light come
# from the words: with an empty description they are read from the pose photo (2026-12-25: same pose in
# a similar place with a similar outfit). Never her face, hair or body: those are the character's own.
ASK_OUTFIT = ("Describe only the clothes and shoes this person wears, each with its exact colour shade (for example navy blue, "
              "light blue, off-white) and cut, in one short phrase of at most 25 words. No jewellery, no objects, nothing that is missing. Do not mention the person, hair, face, body or "
              "pose. For example: "
              "a white ribbed tank top, light blue jeans, white sneakers")
ASK_DOING = ("In one short phrase of at most 15 words: what is this person doing, and where are they looking? Do not mention "
             "clothes, hair or the place. For example: sitting on a chair, holding a cup, looking at the camera")
ASK_PLACE = ("Describe only the place around the person and the light, in one short phrase of at most 35 words: where it is, "
             "the main things in the background with their colours, the time of day and the light. Do not mention any person. "
             "For example: in a small cafe with green chairs and a brick wall, soft morning window light")
# a depth map looks the same from the front and from behind: without these words she turned her back in 2 of 2 photos
ASK_FRONT = "Look at this person's body. Can you see their chest or stomach? Answer yes or no."
ASK_BACK = "Is this person photographed from behind, so that you see their back and the back of their head? Answer yes or no."
# before the outfit and naming chest and stomach: 5 of 5 drafts right; after it, or "the front of her body": 3-4 of 5
FRONT, BEHIND = "seen from the front, her chest and stomach facing the camera", "seen from behind, her back to the camera"
NOT_WORN = re.compile(r"^(?:and\s+)?(?:no|without|bare)\b|\b(?:phone|handle|cup|railing|wristband|bracelet|ring|necklace|earrings?|watch)\b")
ASK_TAKEN = ("How is this photo taken? Answer with one letter. A: a selfie, the person holds the camera at arm's length. B: a mirror "
             "selfie, the phone is visible in a mirror. C: somebody else takes the photo.")
ASK_PHONE = "Is this person holding a phone in front of a mirror? Answer yes or no."
# hard sun gives IOR v3 rippled shadows on her face: in 2-3 of 4 photos with "bright sun", in 0 of 4 with this (12-26)
HARD_SUN = re.compile(r"\b(?P<at>(?:in|under|with)\s+)?(?:the\s+)?(?:(?:very|bright|harsh|direct|strong|intense|hard|midday|noon|dappled|clear|full|sunny)[\s,]+)+(?:natural\s+)?"
                      r"(?:sun(?:light|shine)?|daylight|light)\b", re.IGNORECASE)
SHADOWS = re.compile(r",?\s*(?:and\s+)?(?:casting|creating|with|throwing)\s+(?:[\w-]+\s+){0,3}shadows?\b[^,;]*", re.IGNORECASE)
# the panel's own starts and ends (SHOTS in ghostai_krea2_nodes.js): in ControlNet these now follow the photo by themselves
AUTO_LEADS = {"", "candid photo of", "candid full-length photo of", "front camera selfie of", "mirror selfie of"}
AUTO_POSE = re.compile(r"^(?:seen from several metres away|one outstretched arm cut off by the edge of the photo|reflected in a large mirror, one "
                       r"hand holding a phone at chest height, face above the phone)[,\s]*")
PHONE_END, PLAIN_END = "iPhone photo, Smart HDR, crisp detail, everyday social media photo", "Smart HDR, crisp detail, everyday photo"
ASK_POSE = ("Describe this person's pose for an artist who can't see the photo: standing, sitting, lying or walking and on what, which way the "
            "body and the head are turned, where each leg and foot is, what each arm and hand does. One sentence, at most 45 words. Only what "
            "is visible. Start with the verb, no names, no clothes, no background.")
ASK_AROUND = ("Describe the place behind and around this person: the ground or furniture, walls and buildings, plants and objects, each with its "
              "material and colour, and where they are in the picture. One phrase of at most 40 words. No person, no clothes, no light, no mood.")
ASK_LIGHT = ("Describe the light and colours of this photo in at most 10 words, for example: midday sun, deep blue sky, hard shadows.")
_photo_cache, _shot_cache = {}, {}


def _clauses(text):
    return [c.strip(" .") for c in re.split(r"[,;.]\s+|\.$", text) if c.strip(" .")]


def pose_text(text, facts):
    """The reader's words for her pose, without what it gets wrong: left and right, which way she faces (the map and the pose
    points know), arms the points already describe, legs that aren't in the picture."""
    out, used = [], set()
    for c in _clauses(text):
        if re.search(r"\b(body|torso|head|face)\b.*\b(angled|turned|tilted|facing)|\bgaze|\bpalms", c) and re.search(r"\b(left|right|forward|up|viewer|camera)\b", c):
            continue
        if facts:
            if facts["arms"] and re.search(r"\b(arms?|hands?|elbows?)\b", c) and not re.search(r"\b(cup|phone|bag|book|glass|bottle)", c):
                continue
            thing = re.search(r"\b(cup|phone|bag|book|glass|bottle|lying)", c)
            if (facts["lying"] or facts["legs_said"] or not facts["legs"]) and re.search(r"\b(legs?|feet|foot|knees?)\b", c) and not thing:
                continue
            if (facts["lying"] or not facts["legs"]) and re.search(r"\b(arms?|hands?)\b", c) and not thing:
                continue

        def side(m):
            w = "one" if m[2] not in used else "her other"
            used.add(m[2])
            return f"{w} {m[2]}"
        out.append(re.sub(r"\b(left|right) (arm|hand|leg|foot|knee)\b", side, c))
    return ", ".join(out)


def light_text(text):
    """The light of the photo; hard sun and its shadows are toned down (they print patterns on her face)."""
    return ", ".join(c for c in _clauses(soft_light(text)) if "shadow" not in c)


def place_text(text):
    return ", ".join(c for c in _clauses(text) if not re.search(r"^(all|forming|objects|in outdoor|no )|positioned|surround|\bno \w+ (or|visible)|around the (person|seated)", c))


def soft_light(text):
    """Hard sun in the words read from the pose photo becomes soft daylight (sunset and golden light stay)."""
    text = SHADOWS.sub("", text)
    text = HARD_SUN.sub(lambda m: "in soft daylight" if m["at"] else "soft daylight", text)
    return text.strip(" ,;")


def _phrase(text, limit):
    """One clean phrase from the reader's answer: no quotes, no lead-in, no half sentence at the end."""
    text = re.sub(r"\s+", " ", text.split("\n\n")[0]).strip().strip("\"'`*.,;: ")
    text = re.sub(r"^(?:here is|sure)[^:]*:\s*", "", text)
    text = re.sub(r"^(?:the |this )?(?:person|woman|man|girl|guy|boy|lady|she|he|they)\s+(?:is|are)\s+", "", text)
    text = re.sub(r"^(?:wearing|dressed in)\s+", "", text)
    text = re.sub(r"\.\s+", ", ", text)
    words = text.split(" ")
    if len(words) > limit:   # cut at the last comma that fits
        cut = " ".join(words[:limit])
        text = cut.rsplit(",", 1)[0] if "," in cut else cut
    return text.strip(" ,.;:")


def read_photo(clip, photo, w, h):
    """The pose photo (as the frame crops it) in words: outfit, what the person does, place and light."""
    key = (photo, os.path.getmtime(folder_paths.get_annotated_filepath(photo)), w, h)
    if key in _photo_cache:
        return _photo_cache[key]
    sc = min(1.0, 1024 / max(w, h))
    img = _crop_to(_load_input(photo), int(w * sc), int(h * sc))
    outfit = _phrase(_ask_image(clip, img, ASK_OUTFIT, 80), 32)
    outfit = ", ".join(x for x in outfit.split(", ") if not NOT_WORN.search(x))
    look = next((c for c in _clauses(_ask_image(clip, img, ASK_DOING, 50)) if c.startswith("looking") and "camera" in c), "")
    look = re.split(r" (?:while|as|from|with) ", look)[0]
    doing = ", ".join(x for x in (pose_text(_ask_image(clip, img, ASK_POSE, 110), pose_facts(photo, w, h)), look) if x)
    place = ", ".join(x for x in (place_text(_ask_image(clip, img, ASK_AROUND, 100)), light_text(_ask_image(clip, img, ASK_LIGHT, 40))) if x)
    from .ghostai_krea2_pose import lying_words
    text = ", ".join(x for x in (doing, lying_words(img[0, ..., :3].cpu().numpy()), f"wearing {outfit}" if outfit else "", place) if x)
    log.info("read from the pose photo: %s", text)
    _photo_cache.clear()
    _photo_cache[key] = text
    return text


def pose_said(facts):
    """What the pose points add to the prompt; how much of her is in the picture comes from the map."""
    return [x for x in facts["words"] if not x.startswith(("framed", "her whole body", "close to"))] if facts else []


def read_shot(clip, photo, w, h):
    """How the pose photo is taken: (start of the prompt, pose words, end of the prompt). Until 12-26 a picker in the panel; on
    "Classic" it asked for a full-length photo from metres away, whatever the pose photo showed."""
    key = (photo, os.path.getmtime(folder_paths.get_annotated_filepath(photo)), w, h)
    if key not in _shot_cache:
        facts, pic = pose_facts(photo, w, h), pose_pic(photo, w, h)
        how = _ask_image(clip, pic, ASK_TAKEN, 4)[:1] if clip is not None else "c"
        if how == "b" and not _ask_image(clip, pic, ASK_PHONE, 4).startswith("yes"):
            how = "c"   # a plain photo in a room was called a mirror selfie, and she got a phone
        words = pose_said(facts)
        if not facts and clip is not None:   # no pose points: the reader says which way she is turned
            behind, front = (_ask_image(clip, pic, q, 8).startswith("yes") for q in (ASK_BACK, ASK_FRONT))
            words = [BEHIND] if behind else [FRONT] if front else []
        if how == "b":
            lead, end = "mirror selfie of", PHONE_END
            words.append("one hand holding a phone")
        elif how == "a" and (not facts or facts["close"] > .18):
            lead, end = "front camera selfie of", PHONE_END
        else:
            lead, end = "candid full-length photo of" if facts and facts["full"] else "candid photo of", PLAIN_END
        log.info("pose photo: %s | %s", lead, ", ".join(words))
        while len(_shot_cache) > 7:
            _shot_cache.pop(next(iter(_shot_cache)))
        _shot_cache[key] = (lead, ", ".join(words), end)
    return _shot_cache[key]


IMAGE_SLOT = ("STRING", {"default": "", "tooltip": "Optional photo of your character (only read for her hair and build, "
                         "never used as an image). Upload it in the panel."})


_maps, _map_lock = {}, threading.Lock()


def pose_map(photo, w, h):
    """What ControlNet follows: the pose photo's depth map with its person reshaped to the character's build, and its preview file
    in temp. The last few are kept, so the panel's preview and RUN make each map once."""
    p = folder_paths.get_annotated_filepath(photo)
    key = (p, os.path.getmtime(p), os.path.getsize(p), w, h)
    name = f"ghostai_map_{abs(hash(key)) % 10 ** 12}.png"
    f = os.path.join(folder_paths.get_temp_directory(), name)
    with _map_lock:
        if key not in _maps:
            from .ghostai_krea2_body import reshape
            pic = pose_pic(photo, w, h)
            with torch.inference_mode(False), torch.no_grad():
                d = depth_map(pic, "small")
            try:
                a, note = reshape(d[0, ..., 0].numpy(), pic[0, ..., :3].cpu().numpy())
                d = torch.from_numpy(np.ascontiguousarray(a)).float()[None, ..., None].repeat(1, 1, 1, 3).clamp(0, 1)
            except Exception as e:
                note = f"kept the photo's own outline ({e})"
            log.info("ControlNet: map of %s, her build: %s", photo, note)
            while len(_maps) > 7:
                _maps.pop(next(iter(_maps)))
            _maps[key] = d
        if not os.path.isfile(f):
            os.makedirs(os.path.dirname(f), exist_ok=True)
            Image.fromarray((_maps[key][0].numpy() * 255).astype(np.uint8)).save(f)
        return _maps[key], name


_pics = {}


def pose_pic(photo, w, h):
    """The pose photo as the frame crops it, at part 1's size [1,H,W,3]."""
    p = folder_paths.get_annotated_filepath(photo)
    key = (p, os.path.getmtime(p), os.path.getsize(p), w, h)
    if key not in _pics:
        pic = _crop_to(_load_input(photo), w, h)
        while len(_pics) > 7:
            _pics.pop(next(iter(_pics)))
        _pics[key] = comfy.utils.common_upscale(pic.movedim(-1, 1), w // 2, h // 2, "area", "disabled").movedim(1, -1)
    return _pics[key]


_facts = {}


def pose_facts(photo, w, h):
    """What the pose points say in words (pose_words), kept for the last few photos."""
    p = folder_paths.get_annotated_filepath(photo)
    key = (p, os.path.getmtime(p), w, h)
    if key not in _facts:
        from .ghostai_krea2_pose import pose_words
        pic = pose_pic(photo, w, h)
        while len(_facts) > 7:
            _facts.pop(next(iter(_facts)))
        _facts[key] = pose_words(pic[0, ..., :3].cpu().numpy())
    return _facts[key]


class GhostAIKrea2Scene:
    """Prompt panel for the character text-to-image workflow: you describe the scene, it adds the short template.
    2026-12-24: character only: no trigger = a clear error, no Famegrid mode any more.
    Tested 2026-12-22/23: short prompts beat long descriptions; the words smartphone, phone and friend draw phones and
    hands into the photo; pose words right after the person are followed, at the end they are not; with a character
    the word 'famegrid' (its LoRA is off then) gets printed on signs and shirts."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "scene": ("STRING", {"default": "in an oversized grey sweatshirt, drinking a pint of lager at a small round metal "
                                 "cafe table under a striped awning at night, street lamps and trees, other guests in the "
                                 "background", "multiline": True}),
            "trigger": ("STRING", {"default": "", "tooltip": "Your character LoRA's trigger word (filled in when you pick her LoRA)."}),
            "lead": ("STRING", {"default": SCENE_LEAD}),
            "style": ("STRING", {"default": SCENE_STYLE, "multiline": True}),
            "size": (SIZE_KEYS, {"default": "3:4"}),
            "look": ("STRING", {"default": "", "tooltip": "With a character: her hair, e.g. 'long straight black hair'. "
                                "The photo's first 2 steps run without her LoRA, so they need it in words."}),
            "body_words": ("STRING", {"default": "", "tooltip": "With a character: her build in a few words, e.g. 'a curvy figure "
                                      "with wide hips'. Empty for an average build."}),
            "pose": ("STRING", {"default": "", "tooltip": "How she stands or sits and where she looks, e.g. 'standing facing the "
                                "camera'. Goes right after the person: Krea follows it there."}),
            "front": IMAGE_SLOT, "back": IMAGE_SLOT, "full_body": IMAGE_SLOT,
        }, "optional": {"clip": ("CLIP", {"tooltip": "Krea 2's text encoder: reads the character photos (optional)."}),
            "mode": (["text", "control"], {"default": "text", "tooltip": "text: from your words only. control: pose, framing "
                                           "and room also follow the pose photo (ControlNet)."}),
            "control_photo": IMAGE_SLOT,
            "control_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.5, "step": 0.05,
                                           "tooltip": "How closely the pose photo is followed."}),
        }}

    # with a character: steps 1-2 = plain Krea 2 with 'prompt' (no trigger, her look in words) set up framing, pose and
    # her outline; steps 3-10 = her LoRA alone with 'character_prompt'; then her face is redrawn with 'face_prompt'
    RETURN_TYPES = ("STRING", "INT", "INT", "STRING", "STRING", "STRING", "STRING", CONTROL_TYPE)
    RETURN_NAMES = ("prompt", "width", "height", "name", "face_prompt", "trigger", "character_prompt", "control")
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = CAT
    DESCRIPTION = "Text to image with your character: the short template + her trigger, look and pose + your scene + the style tail, and the render size."

    @classmethod
    def VALIDATE_INPUTS(cls, **kw):
        for k in ("front", "back", "full_body"):
            v = kw.get(k) or ""
            if v and not folder_paths.exists_annotated_filepath(v):
                return f"Character photo not found: {v}"
        v = kw.get("control_photo") or ""
        if kw.get("mode") == "control" and v and not folder_paths.exists_annotated_filepath(v):
            return f"Pose photo not found: {v}"
        return True

    def _control(self, mode, photo, strength, w, h, ui):
        """What ControlNet follows: the pose photo's depth map with her build (pose_map)."""
        if mode != "control":
            return None
        if not photo:
            raise ValueError("ControlNet is on but there's no pose photo: add one in the panel, or switch to Text to image.")
        depth, name = pose_map(photo, w, h)
        ui["gx_depth"] = [name, "pose"]
        return {"depth": depth, "strength": float(strength)}

    def run(self, scene, trigger, lead, style, size, look="", body_words="", pose="", front="", back="", full_body="", clip=None,
            mode="text", control_photo="", control_strength=1.0):
        lead = (lead or "").strip().rstrip(",")
        t = (trigger or "").strip().rstrip(",")
        body = _clean(scene)
        pose = _clean(pose)
        tail = f", {style.strip().lstrip(',').strip()}" if (style or "").strip() else ""
        w, h = SIZES.get(size, SIZES["3:4"])
        if not t:
            raise ValueError("Pick your character first: in 'Your character · LoRA' (bottom left) click the LoRA box and "
                             "pick her LoRA. Its trigger word then fills in by itself.")
        ui = {}
        control = self._control(mode, control_photo, control_strength, w, h, ui)
        if mode == "control" and not body and clip is not None:   # nothing written: a photo like the pose photo
            body = _clean(read_photo(clip, control_photo, w, h))
            ui["gx_scene"] = [body, control_photo]
        if mode == "control" and lead in AUTO_LEADS:
            lead, words, end = read_shot(clip, control_photo, w, h)
            pose = ", ".join(x for x in (words, AUTO_POSE.sub("", pose)) if x)
            if (style or "").strip() in ("", PHONE_END, PLAIN_END):
                tail = f", {end}"
        hair, shape = _clean(look), _clean(body_words)
        if (not hair or not shape) and clip is not None and any(x for x in (front, back, full_body)):
            rh, rs = read_look(clip, front, back, full_body)
            hair, shape = hair or rh, shape or rs
            ui["gx_look"] = [hair, shape]
        # her LoRA has no Famegrid with it (it reshapes her body), so the word only gets printed on signs: drop it
        lead_c = re.sub(r"\bfamegrid\b\s*,?\s*", "", lead, flags=re.IGNORECASE).strip(" ,")
        plain = _clean(re.sub(rf"\b{re.escape(t)}\b('s)?,?\s*", "", body, flags=re.IGNORECASE))
        m = PERSON.match(plain)
        person, rest = (m.group(1), _clean(m.group(2))) if m else ("a young woman", plain)
        lk = ", ".join(x for x in (hair, shape) if x)
        who = f"{person} with {lk}" if lk else person
        mid = ", ".join(x for x in (who, pose, rest) if x)
        text = " ".join(x for x in (lead_c, mid) if x) + tail                  # steps 1-2: plain Krea 2, no trigger
        char = " ".join(x for x in (lead_c, f"{t}, {mid}") if x) + tail        # steps 3-10 and her face
        ui["gx_prompt"] = [char]
        return {"ui": ui, "result": (text, w, h, t, char, t, char, control)}


class GhostAIKrea2ModelSwitch:
    """Picks the models for the two render parts. No character: Famegrid on all steps (its phone-photo look).
    With a character: plain Krea 2 for steps 1-2, her LoRA alone for steps 3-10 and the face (tested 2026-12-23:
    Famegrid with her LoRA gives her exaggerated hips and chest; without it her own body, same realism)."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "trigger": ("STRING", {"forceInput": True}),
            "famegrid_model": ("MODEL", {"lazy": True, "tooltip": "Krea 2 + Famegrid (no character)."}),
            "plain_model": ("MODEL", {"lazy": True, "tooltip": "Krea 2 Raw + Turbo, nothing else."}),
            "character_model": ("MODEL", {"lazy": True, "tooltip": "Krea 2 Raw + Turbo + your character LoRA."}),
        }}

    RETURN_TYPES = ("MODEL", "MODEL")
    RETURN_NAMES = ("photo_model", "character_model")
    FUNCTION = "run"
    CATEGORY = CAT
    DESCRIPTION = "No character: Famegrid on all steps. With your character: plain Krea 2 first, then only her LoRA."

    def check_lazy_status(self, trigger, famegrid_model=None, plain_model=None, character_model=None):
        if (trigger or "").strip():
            return [n for n, v in (("plain_model", plain_model), ("character_model", character_model)) if v is None]
        return ["famegrid_model"] if famegrid_model is None else []

    def run(self, trigger, famegrid_model=None, plain_model=None, character_model=None):
        if (trigger or "").strip():
            return (plain_model, character_model)
        return (famegrid_model, famegrid_model)


NODE_CLASS_MAPPINGS = {
    "GhostAIKrea2PromptModel": GhostAIKrea2PromptModel,
    "GhostAIKrea2Photo": GhostAIKrea2Photo,
    "GhostAIKrea2PromptWriter": GhostAIKrea2PromptWriter,
    "GhostAIKrea2Prompt": GhostAIKrea2Prompt,
    "GhostAIKrea2Scene": GhostAIKrea2Scene,
    "GhostAIKrea2ModelSwitch": GhostAIKrea2ModelSwitch,
    "GhostAIKrea2Depth": GhostAIKrea2Depth,
    "GhostAIKrea2Control": GhostAIKrea2Control,
    "GhostAIKrea2SameLoras": GhostAIKrea2SameLoras,
    "GhostAIKrea2Finish": GhostAIKrea2Finish,
    "GhostAIKrea2LoraLayers": GhostAIKrea2LoraLayers,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "GhostAIKrea2PromptModel": "GhostAI Krea2 Prompt Model",
    "GhostAIKrea2Photo": "GhostAI Krea2 Photo",
    "GhostAIKrea2PromptWriter": "GhostAI Krea2 Prompt Writer",
    "GhostAIKrea2Prompt": "GhostAI Krea2 Prompt",
    "GhostAIKrea2Scene": "GhostAI Krea2 Scene",
    "GhostAIKrea2ModelSwitch": "GhostAI Krea2 Model Switch",
    "GhostAIKrea2Depth": "GhostAI Krea2 Depth Control",
    "GhostAIKrea2Control": "GhostAI Krea2 ControlNet",
    "GhostAIKrea2SameLoras": "GhostAI Krea2 Same LoRAs",
    "GhostAIKrea2Finish": "GhostAI Krea2 iPhone Finish",
    "GhostAIKrea2LoraLayers": "GhostAI Krea2 LoRA (layers)",
}
