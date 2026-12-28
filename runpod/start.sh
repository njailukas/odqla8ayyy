#!/bin/bash
# Ghost AI · Krea2 Image Master: first-start setup for the RunPod template.
#
# The template runs this before the image's own /start.sh (runpod/comfyui, which starts SSH, JupyterLab and ComfyUI). It:
#   1. sets ComfyUI to the tested version (v0.48.0) and installs the Python packages the nodes need,
#   2. installs (or updates) the GhostAI Krea2 nodes, the SesquiLSR nodes and the workflows. There are two versions, side by
#      side: the first one ("Ghost Krea2 Image Master") and v2 ("Ghost Krea2 Image Master v2"). Each has its own nodes
#      folder and its own names, so one never changes the other,
#   3. downloads the models that are missing (about 88 GB, only on the first start),
#   4. hands over to /start.sh, which starts ComfyUI on port 8188.
# Everything lives under /workspace, so on a network volume later starts take about a minute.
# Log: /workspace/ghostai_krea2_setup.log
#
# Environment variables (set them when deploying):
#   CIVITAI_TOKEN=<key>      NEEDED: your free Civitai API key (civitai.com/user/account). The main photo model
#                            (Krea2-SAT-IOR v3) is only given to signed-in accounts.
#   GHOSTAI_UPDATE=0         don't update the nodes on start (default 1: get the latest fixes)
#   GHOSTAI_SKIP_MODELS=1    don't download models (you bring your own on a network volume)

set -uo pipefail

# The template shows CIVITAI_TOKEN with this placeholder so people see where the key goes: that is "no key yet"
[ "${CIVITAI_TOKEN:-}" = "paste-your-civitai-key-here" ] && CIVITAI_TOKEN=""

REPO_URL="${GHOSTAI_REPO:-https://github.com/njailukas/odqla8ayyy.git}"
REPO_BRANCH="${GHOSTAI_BRANCH:-main}"
COMFY_TAG="v0.48.0"
SESQUI="ea7626acf1aa6f849fbd8d8621493d02c00c49a3"      # the tested version (MIT)
# v2's Upscale finds and redraws the eyes with these two node packs. They are installed as they are, from their own pages,
# under their own licences (Impact Pack 9.7.2: GPL-3.0; Impact Subpack 1.3.6: AGPL-3.0). If you already have them, yours stay.
EXTRA_NODES=(
    "ComfyUI-Impact-Pack|ltdrdata/ComfyUI-Impact-Pack|d85521874f1f6491379840b87df31cb281b057e4"
    "ComfyUI-Impact-Subpack|ltdrdata/ComfyUI-Impact-Subpack|b4bf952cde06df01eb3deff27d6dc6a9fc9d464a"
)
ROOT="/workspace/runpod-slim"
COMFY="$ROOT/ComfyUI"
SRC="$ROOT/ghostai-krea2-src"
LOG="/workspace/ghostai_krea2_setup.log"

mkdir -p "$ROOT"
exec 3>&1 4>&2                      # the console, for ComfyUI's own output later
exec > >(tee -a "$LOG") 2>&1
echo "=============================================="
echo " Ghost AI · Krea2 Image Master setup  ($(date -u '+%Y-%m-%d %H:%M UTC'))"
echo "=============================================="

hand_over() {
    echo "[ghostai] starting ComfyUI (the image's /start.sh) ..."
    exec 1>&3 2>&4
    exec /start.sh
}
trap 'echo "[ghostai] setup step failed (see above); starting ComfyUI anyway"; hand_over' ERR

# The venv folder the image's /start.sh uses: the same line, evaluated (COMFYUI_VENV_NAME is set by the image)
VENV_NAME=$(bash -c "$(grep -m1 '^VENV_NAME=' /start.sh); echo \"\$VENV_NAME\"" 2>/dev/null)
VENV_NAME="${VENV_NAME:-${COMFYUI_VENV_NAME:-.venv-cu128}}"
case "$VENV_NAME" in .venv*) ;; *) VENV_NAME=".venv-cu128" ;; esac
VENV="$COMFY/$VENV_NAME"
echo "[ghostai] Python environment: $VENV_NAME"

# ---- 1. ComfyUI --------------------------------------------------------------------------------------------------
if [ ! -d "$COMFY" ]; then
    echo "[ghostai] first start: copying ComfyUI from the image"
    cp -r /opt/comfyui-baked "$COMFY"
fi
# a volume that already has this version or a newer one (the H3 template, your own ComfyUI) is never set back
have=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$COMFY/comfyui_version.py" 2>/dev/null)
if [ "$(printf '%s\n' "${COMFY_TAG#v}" "${have:-0}" | sort -V | tail -n 1)" != "${have:-0}" ]; then
    echo "[ghostai] setting ComfyUI to $COMFY_TAG (was ${have:-unknown})"
    tmp=$(mktemp -d)
    curl -fsSL "https://github.com/comfyanonymous/ComfyUI/archive/refs/tags/${COMFY_TAG}.tar.gz" | tar xz -C "$tmp" --strip-components=1
    # core files only: models, input, output, user, custom nodes and the venv stay as they are
    rsync -a --delete \
        --exclude="/.runpod-bundle-version" --exclude="/.ghostai-*" --exclude="/.venv*" \
        --exclude="/models" --exclude="/input" --exclude="/output" --exclude="/user" \
        --exclude="/custom_nodes" --exclude="/extra_model_paths.yaml" --exclude="/.git" \
        "$tmp/" "$COMFY/"
    rm -rf "$tmp"
    NEED_PIP=1
fi
if [ ! -d "$VENV" ]; then
    echo "[ghostai] creating the Python environment"
    python3.12 -m venv --system-site-packages "$VENV"
    "$VENV/bin/python" -m ensurepip >/dev/null
    NEED_PIP=1
fi

# ---- 2. Nodes + workflow -----------------------------------------------------------------------------------------
if [ ! -d "$SRC/.git" ]; then
    echo "[ghostai] downloading the GhostAI Krea2 nodes"
    rm -rf "$SRC"
    git clone --depth 1 -b "$REPO_BRANCH" "$REPO_URL" "$SRC"
    NEED_PIP=1
elif [ "${GHOSTAI_UPDATE:-1}" = "1" ]; then
    echo "[ghostai] checking for updates"
    old=$(git -C "$SRC" rev-parse HEAD)
    git -C "$SRC" remote set-url origin "$REPO_URL"
    git -C "$SRC" fetch --depth 1 origin "$REPO_BRANCH" && git -C "$SRC" reset --hard FETCH_HEAD >/dev/null
    [ "$old" != "$(git -C "$SRC" rev-parse HEAD)" ] && { echo "[ghostai] nodes updated"; NEED_PIP=1; }
fi
mkdir -p "$COMFY/user/default/workflows"
for pack in ComfyUI-GhostAI-Krea2 ComfyUI-GhostAI-Krea2-V2; do   # the first version and v2: separate folders, separate names
    [ -d "$SRC/$pack" ] || continue
    mkdir -p "$COMFY/custom_nodes/$pack"
    rsync -a --delete --exclude="__pycache__" "$SRC/$pack/" "$COMFY/custom_nodes/$pack/"
done
if [ ! -f "$COMFY/custom_nodes/SesquiLSR/nodes.py" ]; then
    echo "[ghostai] downloading the SesquiLSR nodes"
    mkdir -p "$COMFY/custom_nodes/SesquiLSR"
    curl -fsSL "https://github.com/LoganBooker/SesquiLSR/archive/${SESQUI}.tar.gz" | tar xz -C "$COMFY/custom_nodes/SesquiLSR" --strip-components=1 --exclude="*/benchmark"
fi
for one in "${EXTRA_NODES[@]}"; do
    name=${one%%|*}; rest=${one#*|}
    if [ ! -f "$COMFY/custom_nodes/$name/__init__.py" ]; then
        echo "[ghostai] downloading the $name nodes"
        mkdir -p "$COMFY/custom_nodes/$name"
        curl -fsSL "https://github.com/${rest%%|*}/archive/${rest#*|}.tar.gz" | tar xz -C "$COMFY/custom_nodes/$name" --strip-components=1
        NEED_PIP=1
    fi
done
# a fresh ComfyUI opens its Templates browser over everything: skip that intro (only when there are no settings yet)
[ -f "$COMFY/user/default/comfy.settings.json" ] || echo '{"Comfy.TutorialCompleted": true}' > "$COMFY/user/default/comfy.settings.json"
# The workflow: a copy you edited and saved is never overwritten. A copy that is still exactly what an earlier version of
# this setup installed (or that is missing) gets the new version, so updates reach everyone.
WFDIR="$COMFY/user/default/workflows"
SHIPPED="$WFDIR/.ghostai-krea2-shipped"
for wf in "$SRC"/workflows/*.json; do
    name=$(basename "$wf"); dst="$WFDIR/$name"
    new=$(sha256sum "$wf" | cut -d' ' -f1)
    if [ ! -f "$dst" ]; then
        cp "$wf" "$dst"
        continue
    fi
    cur=$(sha256sum "$dst" | cut -d' ' -f1)
    [ "$cur" = "$new" ] && continue
    if grep -qxF "$cur  $name" "$SHIPPED" 2>/dev/null; then
        cp "$wf" "$dst"
        echo "[ghostai] updated workflow: $name"
    else
        cp "$wf" "$WFDIR/${name%.json} (new version).json"
        echo "[ghostai] kept your edited '$name'; the new version is next to it as '${name%.json} (new version).json'"
    fi
done
( cd "$SRC/workflows" && sha256sum *.json ) > "$SHIPPED"

if [ "${NEED_PIP:-0}" = "1" ] || [ ! -f "$VENV/.ghostai-krea2-pip-done" ]; then
    echo "[ghostai] installing Python packages (a few minutes on the first start)"
    # keep the image's PyTorch / CUDA build; everything else follows ComfyUI
    pins=$(mktemp)
    grep -E '^(torch|torchvision|torchaudio|triton|xformers)==' /opt/comfyui-runtime-constraints.txt > "$pins" 2>/dev/null || true
    reqs=(-r "$COMFY/requirements.txt" -r "$COMFY/custom_nodes/ComfyUI-GhostAI-Krea2/requirements.txt")
    for more in ComfyUI-GhostAI-Krea2-V2 ComfyUI-Impact-Pack ComfyUI-Impact-Subpack; do
        [ -f "$COMFY/custom_nodes/$more/requirements.txt" ] && reqs+=(-r "$COMFY/custom_nodes/$more/requirements.txt")
    done
    PIP_CONSTRAINT="$pins" "$VENV/bin/python" -m pip install -q --disable-pip-version-check "${reqs[@]}"
    rm -f "$pins"
    touch "$VENV/.ghostai-krea2-pip-done"
fi

# ---- 3. Models ---------------------------------------------------------------------------------------------------
KREA="https://huggingface.co/Comfy-Org/Krea-2/resolve/main"
QWEN="https://huggingface.co/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files"
DA="https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf/resolve/main"
IOR="diffusion_models/Krea2-SAT-IORv3.safetensors"
MODELS=(
    "diffusion_models/krea2_raw_fp8_scaled.safetensors|$KREA/diffusion_models/krea2_raw_fp8_scaled.safetensors"
    "text_encoders/qwen3vl_4b_bf16.safetensors|$KREA/text_encoders/qwen3vl_4b_bf16.safetensors"
    "loras/krea2_turbo_lora_rank_64_bf16.safetensors|$KREA/loras/krea2_turbo_lora_rank_64_bf16.safetensors"
    "vae/Wan2_1_VAE_fp32.safetensors|https://huggingface.co/Kijai/WanVideo_comfy/resolve/main/Wan2_1_VAE_fp32.safetensors"
    # ControlNet (first version)
    "loras/depth-control-lora.safetensors|https://huggingface.co/Patil/Krea-2-depth-controlnet/resolve/main/depth-control-lora.safetensors"
    "depth_anything/Depth-Anything-V2-Small-hf/model.safetensors|$DA/model.safetensors"
    "depth_anything/Depth-Anything-V2-Small-hf/config.json|$DA/config.json"
    "depth_anything/Depth-Anything-V2-Small-hf/preprocessor_config.json|$DA/preprocessor_config.json"
    # Fix
    "diffusion_models/qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors|https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning/resolve/main/qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"
    "text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors|$QWEN/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors"
    "vae/qwen_image_vae.safetensors|$QWEN/vae/qwen_image_vae.safetensors"
    # v2 · ControlNet: the pose LoRA and the pose reader (both Apache-2.0)
    "loras/krea2_turbo_openpose_controlnet.safetensors|https://huggingface.co/thedeoxen/Krea-2-pose-controlnet/resolve/main/krea2_turbo_openpose_controlnet.safetensors"
    "dwpose/dw-ll_ucoco_384_bs5.torchscript.pt|https://huggingface.co/hr16/DWPose-TorchScript-BatchSize5/resolve/main/dw-ll_ucoco_384_bs5.torchscript.pt"
    # v2 · Upscale
    "text_encoders/qwen3vl_4b_fp8_scaled.safetensors|$KREA/text_encoders/qwen3vl_4b_fp8_scaled.safetensors"
    "upscale_models/RealESRGAN_x2.pth|https://huggingface.co/ai-forever/Real-ESRGAN/resolve/main/RealESRGAN_x2.pth"
)
LATE=()
if [ -n "${CIVITAI_TOKEN:-}" ]; then   # from Civitai, with your own key
    MODELS+=("$IOR|https://civitai.com/api/download/models/3317204?fileId=3202897")
    # v2 · Upscale: the skin LoRA (inlineresearch), the Snapshot LoRA (MonkeyForever) and Muse by Stable Yogi (v3.5 Int8
    # Extended, 12.6 GB: eyes and hair). Upscale also runs without them: Krea 2 then does the eyes and hair.
    MODELS+=("loras/inline-skin-lora-krea-2-raw.safetensors|https://civitai.com/api/download/models/3167109?fileId=3047552")
    MODELS+=("loras/RealisticSnapshotKrea2V2.safetensors|https://civitai.com/api/download/models/3371723?fileId=3260432")
    # v2 · Upscale: the eye finder (Eye detect by Sindyxx, 22 MB). Without it the built-in eye step runs.
    MODELS+=("ultralytics/bbox/Eyes.pt|https://civitai.com/api/download/models/2646753?fileId=2534425")
    # Muse comes last and on its own: 12.6 GB is the one file a nearly full volume may not have room for
    LATE+=("diffusion_models/Krea2/museByStableYogi_v35Int8Extended.safetensors|https://civitai.com/api/download/models/3258954?fileId=3142504")
fi
fetch() {   # fetch <path under models/> <url>: resumable, the file only appears once it is complete
    local dst="$COMFY/models/$1" url="$2" auth=()
    [ -s "$dst" ] && return 0
    mkdir -p "$(dirname "$dst")"
    # the key goes in a header (never in the URL or the log) and only to Civitai
    case "$url" in https://civitai.com/*) auth=(-H "Authorization: Bearer $CIVITAI_TOKEN") ;; esac
    for try in 1 2 3 4 5; do
        if curl -fL --retry 5 --retry-delay 5 -C - -s "${auth[@]}" -o "$dst.part" "$url"; then
            # a sign-in page instead of the model: the key is wrong
            if head -c 1 "$dst.part" | grep -q "<"; then
                rm -f "$dst.part"; echo "[ghostai]   FAILED: $1: Civitai did not accept your key"; return 1
            fi
            mv "$dst.part" "$dst"; echo "[ghostai]   done: $1 ($(du -h "$dst" | cut -f1))"; return 0
        fi
        echo "[ghostai]   retry $try: $1"; sleep 10
    done
    echo "[ghostai]   FAILED: $1"; return 1
}
if [ "${GHOSTAI_SKIP_MODELS:-0}" != "1" ]; then
    missing=0
    for m in "${MODELS[@]}" "${LATE[@]}"; do [ -s "$COMFY/models/${m%%|*}" ] || missing=$((missing + 1)); done
    if [ "$missing" -gt 0 ]; then
        echo "[ghostai] downloading $missing model file(s): about 88 GB on a first start (15-30 minutes), about 20 GB when only v2 is new"
        free=$(df -BG --output=avail /workspace | tail -n 1 | tr -dc '0-9')
        [ "${free:-0}" -lt 10 ] && echo "[ghostai] NOTE: only ${free} GB free on /workspace; a first start needs about 95 GB, v2 alone about 20 GB"
        pids=()
        for m in "${MODELS[@]}"; do fetch "${m%%|*}" "${m#*|}" & pids+=($!); done
        for p in "${pids[@]}"; do wait "$p" || true; done
        for m in "${LATE[@]}"; do   # optional files: when one doesn't fit, nothing of it is left behind
            fetch "${m%%|*}" "${m#*|}" || { rm -f "$COMFY/models/${m%%|*}.part"; echo "[ghostai]   left out: ${m%%|*} (v2's Upscale works without it)"; }
        done
    fi
    if [ ! -s "$COMFY/models/$IOR" ]; then
        echo "[ghostai] ######################################################################"
        echo "[ghostai] ## THE MAIN PHOTO MODEL IS MISSING: RUN will not work yet.          ##"
        echo "[ghostai] ## The Civitai key is missing or wrong. Put your free API key in     ##"
        echo "[ghostai] ## CIVITAI_TOKEN (Edit pod ->                                       ##"
        echo "[ghostai] ## Environment variables) and restart the pod.                      ##"
        echo "[ghostai] ######################################################################"
    else
        echo "[ghostai] models ready"
    fi
fi

trap - ERR
echo "[ghostai] setup done. ComfyUI opens on port 8188 in a moment. Under Workflows: 'Ghost Krea2 Image Master' (first version) and 'Ghost Krea2 Image Master v2'."
hand_over
