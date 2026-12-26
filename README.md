# Ghost AI · Krea2 Image Master

One ComfyUI workflow that makes real-looking phone photos of **your own character** (your Krea 2 character LoRA). Two ways to a photo:

- **Prompt**: describe the scene in a few words.
- **ControlNet**: drop in any photo and your character does the same pose in a similar place, with her own face and body.

Something off in a photo? **Fix this** changes just that one thing (a mug, text on a sign, a logo).

## Before you start: add your Civitai key
The main photo model is on Civitai, which only gives it to signed-in accounts. The account and the key are free.
1. Sign in at civitai.com, open your account settings and create a key under **API Keys**.
2. On this deploy page press **Edit Template**, open **Environment Variables** and replace the text in `CIVITAI_TOKEN` with your key.

Without the key everything else installs, but **RUN won't work**. Keep the key private: don't share a screenshot that shows it.

## How to start
1. **Choose how to run it:**
   - **Quick session (no volume):** just deploy. Everything is deleted when the pod stops, so download the photos you want to keep and **Terminate** the pod when you're done. Every session runs the full setup again.
   - **Keep your setup (network volume):** first create one in **Storage → New Network Volume** (100 GB, in a data center that has your GPU), then select it at the top of this page. Models, LoRAs and photos stay on the volume.
   - Global volumes don't work with this template.
2. Pick a GPU with **24 GB+ VRAM** and at least **48 GB of RAM** (RTX PRO 4000/4500, RTX 4090, L4 ...).
3. **First start takes about 10-25 minutes**: ComfyUI, the nodes and about 67 GB of models are installed. Follow it in **Logs**; it ends with `setup done`.
4. **Connect → HTTP 8188** opens ComfyUI.
5. Put your character LoRA in `ComfyUI/models/loras`: open **Connect → HTTP 8888** (JupyterLab), go to `runpod-slim/ComfyUI/models/loras` and drag the file in. Then press **Refresh list** in the workflow.
6. ComfyUI first opens its own sample with red boxes: ignore it. Open **Workflows** (left side) → **Ghost Krea2 Image Master**. The READ ME note inside explains every step.

Anyone who has your pod's web address can open it, so don't share the address, and terminate the pod when you're done.

Optional environment variables: `GHOSTAI_UPDATE=0` (don't update the nodes on start), `GHOSTAI_SKIP_MODELS=1` (bring your own models).

Licenses: Krea 2 and the models built on it are under the [Krea 2 Community License](https://krea.ai/krea-2-licensing) (commercial use below $1M yearly revenue). Read it before commercial use. Adults only; AI-generated characters only. Say that photos are AI-generated where the law or the platform asks for it.
