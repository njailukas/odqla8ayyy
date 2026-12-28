"""The stick figure as a reference picture for Krea 2, kept apart from the photo: the figure's tokens only look at each
other (their keys/values are worked out once, at t=0) and the photo looks at them on every step. The pose LoRA was trained
this way; ComfyUI's own reference route lets the figure see the photo too and left dark blotches (12-25 test).

Adapted from comfyui-krea2-ostris-edit (https://github.com/ostris/comfyui-krea2-ostris-edit):

MIT License. Copyright (c) 2026 Ostris, LLC
Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation
files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy,
modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:
The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""
import torch
import torch.nn.functional as F
from einops import rearrange

import comfy.ldm.common_dit
import comfy.patcher_extension
import comfy.utils
from comfy.ldm.flux.layers import timestep_embedding
from comfy.ldm.flux.math import apply_rope
from comfy.ldm.modules.attention import optimized_attention_masked

KEY = "ghostai_krea2v2_pose"


def _attention(attn, x, freqs, keep=None, extra=None, transformer_options={}):
    """Krea 2's own attention; keep: a list that gets this block's keys/values; extra: keys/values to look at as well."""
    q, k, v, gate = attn.wq(x), attn.wk(x), attn.wv(x), attn.gate(x)
    q = rearrange(q, "B L (H D) -> B H L D", H=attn.heads)
    k = rearrange(k, "B L (H D) -> B H L D", H=attn.kvheads)
    v = rearrange(v, "B L (H D) -> B H L D", H=attn.kvheads)
    q, k = attn.qknorm(q, k)
    q, k = apply_rope(q, k, freqs)
    if keep is not None:
        keep.append((k, v))
    if extra is not None:
        k = torch.cat((k, extra[0].to(k.dtype)), dim=2)
        v = torch.cat((v, extra[1].to(v.dtype)), dim=2)
    if attn.kvheads != attn.heads:
        rep = attn.heads // attn.kvheads
        k, v = k.repeat_interleave(rep, dim=1), v.repeat_interleave(rep, dim=1)
    out = optimized_attention_masked(q, k, v, attn.heads, mask=None, skip_reshape=True, transformer_options=transformer_options)
    return attn.wo(out * F.sigmoid(gate))


def _block(block, x, vec, freqs, keep=None, extra=None, transformer_options={}):
    prescale, preshift, pregate, postscale, postshift, postgate = block.mod(vec)
    x = x + pregate * _attention(block.attn, (1 + prescale) * block.prenorm(x) + preshift, freqs, keep, extra, transformer_options)
    return x + postgate * block.mlp((1 + postscale) * block.postnorm(x) + postshift)


def _patches(dit, x, index, bs):
    """Latent [B,C,H,W] -> tokens and their places (axis 0: 0 = the photo, 1 = the first reference picture)."""
    p = dit.patch
    x = comfy.ldm.common_dit.pad_to_patch_size(x, (p, p))
    h, w = x.shape[-2] // p, x.shape[-1] // p
    ids = torch.zeros(h, w, 3, device=x.device, dtype=torch.float32)
    ids[..., 0] = index
    ids[..., 1] = torch.arange(h, device=x.device, dtype=torch.float32)[:, None]
    ids[..., 2] = torch.arange(w, device=x.device, dtype=torch.float32)[None, :]
    return rearrange(x, "b c (h ph) (w pw) -> b (h w) (c ph pw)", ph=p, pw=p), ids.reshape(1, h * w, 3).repeat(bs, 1, 1), h, w


def _time(dit, t, dtype):
    e = dit.tmlp(timestep_embedding(t, dit.tdim).unsqueeze(1).to(dtype))
    return e, dit.tproj(e)


def _figure(dit, latent, timesteps, bs, device, dtype, opts):
    """Keys/values of the figure's tokens in every block: the same on every step, so one pass per photo."""
    ref = comfy.utils.repeat_to_batch_size(latent.to(device, dtype), bs)
    tok, ids, _, _ = _patches(dit, ref, 1, bs)
    h = dit.first(tok)
    _, vec = _time(dit, torch.zeros_like(timesteps), h.dtype)
    freqs, out = dit.pe_embedder(ids), []
    for b in dit.blocks:
        h = _block(b, h, vec, freqs, keep=out, transformer_options=opts)
    return out


def _photo(dit, x, timesteps, context, figure, opts):
    """Krea 2's forward (text + photo), with the figure's keys/values to look at in every block."""
    bs, _, H, W = x.shape
    img, ids, h, w = _patches(dit, x, 0, bs)
    img = dit.first(img)
    t, vec = _time(dit, timesteps, img.dtype)
    context = dit.txtmlp(dit.txtfusion(dit._unpack_context(context), mask=None, transformer_options=opts))
    n = context.shape[1]
    y = torch.cat((context, img), dim=1)
    freqs = dit.pe_embedder(torch.cat((torch.zeros(bs, n, 3, device=x.device, dtype=torch.float32), ids), dim=1))
    for b, kv in zip(dit.blocks, figure):
        y = _block(b, y, vec, freqs, extra=kv, transformer_options=opts)
    out = dit.last(y, t)[:, n:n + img.shape[1], :]
    out = rearrange(out, "b (h w) (c ph pw) -> b c (h ph) (w pw)", h=h, w=w, ph=dit.patch, pw=dit.patch, c=dit.channels)
    return out[:, :, :H, :W]


def follow_figure(model, latent, stop=None):
    """model: with the pose LoRA on it; latent: the figure at exactly the size being sampled (process_latent_in done);
    stop: below this noise level the figure isn't looked at any more."""
    m = model.clone()
    kept = {}

    def wrapper(executor, *args, **kwargs):
        x, timesteps, context = args[0], args[1], args[2]
        opts = kwargs.get("transformer_options") or next((a for a in reversed(args) if isinstance(a, dict)), {})
        if stop is not None and opts.get("sigmas") is not None and float(opts["sigmas"].max()) < stop:
            kept.clear()
            return executor(*args, **kwargs)
        dit, video = executor.class_obj, x.ndim == 5
        shape = x.shape
        if video:   # Wan-style latents: [B,C,T,H,W], one frame
            x = x.movedim(2, 1).reshape(shape[0] * shape[2], shape[1], shape[3], shape[4])
        plan, now = opts.get("sample_sigmas"), opts.get("sigmas")
        now = float(now.max()) if now is not None else None
        if plan is None or now is None or now >= float(plan[0]) * 0.9999 or kept.get("bs") != x.shape[0]:   # a new photo
            kept.update(bs=x.shape[0], kv=_figure(dit, latent, timesteps, x.shape[0], x.device, x.dtype, opts))
        out = _photo(dit, x, timesteps, context, kept["kv"], opts)
        if plan is not None and now is not None and len(plan) > 1 and now <= float(plan[-2]) * 1.0001:
            kept.clear()   # last step: give the memory back before the full-size part
        return out.reshape(shape[0], shape[2], *out.shape[1:]).movedim(1, 2) if video else out

    # the figure's keys/values stay between steps: with any "patches" set, ComfyUI doesn't reuse the memory they're in
    to = m.model_options.setdefault("transformer_options", {})
    to["patches"] = {**to.get("patches", {}), KEY: []}
    m.add_wrapper_with_key(comfy.patcher_extension.WrappersMP.DIFFUSION_MODEL, KEY, wrapper)
    return m
