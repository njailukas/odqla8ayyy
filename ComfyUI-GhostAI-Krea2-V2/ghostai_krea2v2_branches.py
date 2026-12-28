"""The two ways to a photo (2026-12-26): your character on top, then Prompt or ControlNet, each its own panel with its own RUN.
The panels are thin: GhostAIKrea2V2Scene (ghostai_krea2v2_nodes.py) still writes the prompt and reads the pose photo, so both
branches give exactly what its Text to image / ControlNet switch gave. Only the branch that is picked runs (lazy inputs)."""
import asyncio

import folder_paths

from .ghostai_krea2v2_nodes import CAT, CONTROL_TYPE, IMAGE_SLOT, SCENE_LEAD, SCENE_STYLE, SIZE_KEYS, SIZES, GhostAIKrea2V2Scene, pose_facts, pose_map, pose_said, read_look, _clean

CHARACTER, SHOT = "GHOSTAI_KREA2V2_CHARACTER", "GHOSTAI_KREA2V2_SHOT"
WORDS = {
    "scene": ("STRING", {"default": "", "multiline": True, "tooltip": "What she wears, what she does, where, the light."}),
    "pose": ("STRING", {"default": "", "tooltip": "How the photo is taken, then her pose and expression."}),
    "size": (SIZE_KEYS, {"default": "3:4"}),
    "lead": ("STRING", {"default": SCENE_LEAD}),
    "style": ("STRING", {"default": SCENE_STYLE, "multiline": True}),
}
CLIP_IN = ("CLIP", {"tooltip": "Krea 2's text encoder: also reads the photos."})


class GhostAIKrea2V2Character:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "trigger": ("STRING", {"default": "", "tooltip": "Your character LoRA's trigger word (filled in when you pick her LoRA)."}),
            "look": ("STRING", {"default": "", "tooltip": "Her hair in words, e.g. 'long straight black hair'. Empty: her LoRA, or read from her photos."}),
            "body_words": ("STRING", {"default": "", "tooltip": "Her build in a few words. Empty: her LoRA, or read from her photos."}),
            "front": IMAGE_SLOT, "back": IMAGE_SLOT, "full_body": IMAGE_SLOT,
        }, "optional": {"clip": CLIP_IN}}

    RETURN_TYPES, RETURN_NAMES = (CHARACTER,), ("character",)
    FUNCTION, CATEGORY = "run", CAT
    DESCRIPTION = "Your character: her trigger word, and her hair and build in words (typed, or read from up to three photos)."

    @classmethod
    def VALIDATE_INPUTS(cls, front="", back="", full_body=""):
        for v in (front, back, full_body):
            if v and not folder_paths.exists_annotated_filepath(v):
                return f"Character photo not found: {v}"
        return True

    def run(self, trigger, look="", body_words="", front="", back="", full_body="", clip=None):
        t = (trigger or "").strip().rstrip(",")
        if not t:
            raise ValueError("Pick your character first: click 'Her LoRA' in the top panel. Her trigger word then fills in by itself.")
        ui, hair, shape = {}, _clean(look), _clean(body_words)
        if (not hair or not shape) and clip is not None and (front or back or full_body):
            rh, rs = read_look(clip, front, back, full_body)
            hair, shape = hair or rh, shape or rs
            ui["g2x_look"] = [hair, shape]
        return {"ui": ui, "result": ({"trigger": t, "look": hair, "body_words": shape},)}


def _shot(character, clip, **kw):
    r = GhostAIKrea2V2Scene().run(clip=clip, **character, **kw)
    text, w, h, name, _, trigger, prompt, control = r["result"]
    return {"ui": r["ui"], "result": ({"prompt": prompt, "width": w, "height": h, "name": name, "trigger": trigger, "control": control},)}


class GhostAIKrea2V2PromptBranch:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"character": (CHARACTER,), **WORDS}, "optional": {"clip": CLIP_IN}}

    RETURN_TYPES, RETURN_NAMES = (SHOT,), ("shot",)
    FUNCTION, CATEGORY = "run", CAT
    DESCRIPTION = "Branch A: the photo from your words."

    def run(self, character, scene, pose, size, lead, style, clip=None):
        return _shot(character, clip, scene=scene, pose=pose, size=size, lead=lead, style=style)


class GhostAIKrea2V2ControlBranch:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"character": (CHARACTER,), "control_photo": IMAGE_SLOT,
                             "control_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.5, "step": 0.05,
                                                            "tooltip": "How closely the pose is followed."}), **WORDS,
                             "lead": ("STRING", {"default": "", "tooltip": "Empty: follows how the pose photo is taken."}),
                             "style": ("STRING", {"default": "", "multiline": True, "tooltip": "Empty: follows how the pose photo is taken."})},
                "optional": {"clip": CLIP_IN}}

    RETURN_TYPES, RETURN_NAMES = (SHOT,), ("shot",)
    FUNCTION, CATEGORY = "run", CAT
    DESCRIPTION = "Branch B: your character in the pose of any photo (ControlNet)."

    # a missing pose photo is only a problem when this branch runs, so it's checked there (ComfyUI validates both branches)
    def run(self, character, control_photo, control_strength, scene, pose, size, lead, style, clip=None):
        if not control_photo:
            raise ValueError("ControlNet has no pose photo yet: drop one in the first box of the ControlNet panel.")
        if not folder_paths.exists_annotated_filepath(control_photo):
            raise ValueError(f"The pose photo is gone ({control_photo}): drop it in the ControlNet panel again.")
        return _shot(character, clip, scene=scene, pose=pose, size=size, lead=lead, style=style, mode="control",
                     control_photo=control_photo, control_strength=control_strength)


class GhostAIKrea2V2Branch:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"branch": (["prompt", "control"], {"default": "prompt", "tooltip": "Set by the RUN button you press."})},
                "optional": {"prompt_shot": (SHOT, {"lazy": True}), "control_shot": (SHOT, {"lazy": True})}}

    RETURN_TYPES = ("STRING", "INT", "INT", "STRING", "STRING", CONTROL_TYPE)
    RETURN_NAMES = ("prompt", "width", "height", "name", "trigger", "control")
    FUNCTION, CATEGORY = "run", CAT
    DESCRIPTION = "Sends the branch you picked (Prompt or ControlNet) to the render. The other one doesn't run."

    def check_lazy_status(self, branch, prompt_shot=None, control_shot=None):
        k, v = ("control_shot", control_shot) if branch == "control" else ("prompt_shot", prompt_shot)
        return [k] if v is None else []

    def run(self, branch, prompt_shot=None, control_shot=None):
        s = control_shot if branch == "control" else prompt_shot
        if s is None:
            raise ValueError(f"The {'ControlNet' if branch == 'control' else 'Prompt'} panel isn't connected: open the workflow again.")
        return tuple(s[k] for k in ("prompt", "width", "height", "name", "trigger", "control"))


try:
    from aiohttp import web
    from server import PromptServer

    @PromptServer.instance.routes.get("/ghostai_krea2v2/pose")
    async def _g2x_pose(request):
        """The map of a pose photo right after it's dropped in (the same one RUN uses)."""
        photo, size = request.query.get("photo", ""), request.query.get("size", "3:4")
        try:
            if not photo or not folder_paths.exists_annotated_filepath(photo):
                return web.Response(status=404, text="photo not found")
            w, h = SIZES.get(size, SIZES["3:4"])
            loop = asyncio.get_running_loop()
            _, f = await loop.run_in_executor(None, pose_map, photo, w, h)
            facts = await loop.run_in_executor(None, pose_facts, photo, w, h)
            return web.json_response({"file": f, "words": pose_said(facts), "full": bool(facts and facts["full"])})
        except Exception as e:
            return web.Response(status=400, text=str(e))
except Exception as e:   # no server (tests)
    print(f"[GhostAI Krea2] pose preview off: {e}")

NODE_CLASS_MAPPINGS = {"GhostAIKrea2V2Character": GhostAIKrea2V2Character, "GhostAIKrea2V2PromptBranch": GhostAIKrea2V2PromptBranch,
                       "GhostAIKrea2V2ControlBranch": GhostAIKrea2V2ControlBranch, "GhostAIKrea2V2Branch": GhostAIKrea2V2Branch}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2V2Character": "GhostAI Krea2 v2 Character", "GhostAIKrea2V2PromptBranch": "GhostAI Krea2 v2 Prompt Branch",
                              "GhostAIKrea2V2ControlBranch": "GhostAI Krea2 v2 ControlNet Branch", "GhostAIKrea2V2Branch": "GhostAI Krea2 v2 Branch"}
