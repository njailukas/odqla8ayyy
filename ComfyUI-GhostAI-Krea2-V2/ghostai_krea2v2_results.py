"""The server side of the Krea2 gallery's "Earlier" list: listing earlier results, small thumbnails, and
deleting one result or all of them (only files named like the gallery's results, in the output folder itself), and one
zip with every result."""

import asyncio
import os
import re
import struct
import tempfile
import time
import zipfile

from PIL import Image

import folder_paths

# ---- the gallery's "Earlier" list: every result of one prefix in the output folder, newest first
def _character_names():
    """Saved characters' names as the gallery writes them into file names (see ghostai_gallery.character_name)."""
    d = os.path.join(folder_paths.get_output_directory(), "characters")
    try:
        names = [n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)) and not n.startswith(".")]
    except OSError:
        return []
    out = {re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9\-]", "-", n.strip())).strip("-")[:40] for n in names}
    return sorted((n for n in out if n), key=len, reverse=True)


def _pattern(prefix):
    if not re.fullmatch(r"[A-Za-z0-9_\-]{3,60}", prefix or ""):
        raise ValueError("bad prefix")
    # "<prefix>_00001_.png", an older "Mia_ghostai_content_00001_.png", and for content the newer
    # "Mia_00001_.png": only names of saved characters, so other workflows' files ("ComfyUI_00001_.png") never show
    alts = [rf"(?:[A-Za-z0-9\-]{{1,40}}_)?{re.escape(prefix)}"]
    return re.compile(rf"^(?:{'|'.join(alts)})_(up_)?\d{{5}}_\.png$")


NAMED = re.compile(r"^[A-Za-z0-9\-]{1,40}_\d+\.png$")   # "<Name>_<n>.png" in the "<prefix>" subfolder


def list_results(prefix, limit=200):
    pat, out = _pattern(prefix), folder_paths.get_output_directory()
    items = []
    for f in os.listdir(out):
        if pat.match(f):
            p = os.path.join(out, f)
            items.append({"filename": f, "subfolder": "", "type": "output", "mtime": os.path.getmtime(p),
                          "upscaled": "_up_" in f})
    sub = os.path.join(out, prefix)
    if os.path.isdir(sub):
        for f in os.listdir(sub):
            if NAMED.match(f):
                items.append({"filename": f, "subfolder": prefix, "type": "output",
                              "mtime": os.path.getmtime(os.path.join(sub, f)), "upscaled": False})
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items[:limit]


FIXED = re.compile(r"^[A-Za-z0-9\-]{1,40}_\d+(?:_(?:fix|upscaled)(?:_\d+)?)+\.png$")   # a result's fixed / upscaled versions


def zip_files(prefix):
    """Every result of this gallery (no limit) plus the fixed versions, oldest first: [(name, path)]."""
    out = folder_paths.get_output_directory()
    files = [(x["filename"], os.path.join(out, x["subfolder"], x["filename"])) for x in list_results(prefix, None)]
    sub = os.path.join(out, prefix)
    if os.path.isdir(sub):
        files += [(f, os.path.join(sub, f)) for f in os.listdir(sub) if FIXED.match(f)]
    return sorted((f for f in files if os.path.isfile(f[1])), key=lambda f: os.path.getmtime(f[1]))


class _Pipe:
    """Takes what zipfile writes and hands it on in pieces, so a big zip needs no disk space and hardly any memory."""
    def __init__(self):
        self.buf = bytearray()

    def write(self, b):
        self.buf += b
        return len(b)

    def flush(self):
        pass

    def take(self):
        b, self.buf = bytes(self.buf), bytearray()
        return b


# what a clean PNG keeps: the picture and its colours. Everything else (prompt, workflow, EXIF, notes) is left out
PNG_KEEP = {b"IHDR", b"PLTE", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"sBIT", b"IDAT", b"IEND"}


def photo_chunks(src, clean=False, step=1 << 20):
    """An open photo file in pieces. clean: a PNG without its metadata, the pixels untouched (nothing is re-encoded)."""
    sig = src.read(8)
    if not clean or sig != b"\x89PNG\r\n\x1a\n":
        src.seek(0)
        while chunk := src.read(step):
            yield chunk
        return
    yield sig
    while len(head := src.read(8)) == 8:
        size, kind = struct.unpack(">I4s", head)
        if kind not in PNG_KEEP:
            src.seek(size + 4, 1)
            continue
        yield head
        left = size + 4   # the data and its checksum
        while left > 0 and (chunk := src.read(min(step, left))):
            left -= len(chunk)
            yield chunk
        if kind == b"IEND":
            return


def zip_stream(files, clean=False):
    """The zip in pieces. Stored, not packed: PNGs don't get smaller. A photo deleted meanwhile is left out."""
    pipe = _Pipe()
    with zipfile.ZipFile(pipe, "w", zipfile.ZIP_STORED) as z:
        for name, path in files:
            try:
                info, src = zipfile.ZipInfo.from_file(path, name), open(path, "rb")
            except OSError:
                continue
            with src, z.open(info, "w") as dst:
                for chunk in photo_chunks(src, clean):
                    dst.write(chunk)
                    yield pipe.take()
            yield pipe.take()
    yield pipe.take()


def delete_result(prefix, filename, subfolder=""):
    """Deletes one result the user picked in the gallery (only a file named like this gallery's results, in the output
    folder itself or in its '<prefix>' subfolder)."""
    if os.path.basename(filename) != filename:
        raise ValueError("not a result of this gallery")
    if subfolder:
        if subfolder != prefix or not NAMED.match(filename):
            raise ValueError("not a result of this gallery")
        _pattern(prefix)  # checks the prefix itself
        p = os.path.join(folder_paths.get_output_directory(), prefix, filename)
    elif _pattern(prefix).match(filename):
        p = os.path.join(folder_paths.get_output_directory(), filename)
    else:
        raise ValueError("not a result of this gallery")
    if not os.path.isfile(p):
        raise ValueError("already gone")
    os.remove(p)
    return {"deleted": filename}


THUMB_TYPES = ("output", "input", "temp")


def photo_file(filename, subfolder="", type="output"):
    """The full path of a photo in ComfyUI's output / input / temp folders (nothing outside them)."""
    if type not in THUMB_TYPES or os.path.basename(filename) != filename or not filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise ValueError("bad name")
    base = os.path.abspath(folder_paths.get_directory_by_type(type))
    src = os.path.abspath(os.path.join(base, subfolder or "", filename))
    if os.path.commonpath([base, src]) != base:
        raise ValueError("bad path")
    if not os.path.isfile(src):
        raise FileNotFoundError(filename)
    return src


def thumb_path(filename, w=320, subfolder="", type="output"):
    """A small JPEG of an image for the panels (the gallery grid, the Character Sheet tiles), cached on the machine's
    temp disk. Only files inside ComfyUI's output / input / temp folders; the cache name carries the file's time and size,
    so a replaced image gets a new thumbnail."""
    src = photo_file(filename, subfolder, type)
    w = max(64, min(2400, int(w)))
    # on the machine's own temp disk: fast, and kept when ComfyUI restarts (ComfyUI empties its temp folder on start)
    d = os.path.join(tempfile.gettempdir(), "ghostai_thumbs")
    os.makedirs(d, exist_ok=True)
    st = os.stat(src)
    tag = re.sub(r"[^A-Za-z0-9_-]", "_", f"{type}_{subfolder}_{filename.rsplit('.', 1)[0]}")[-120:]
    p = os.path.join(d, f"{tag}_{int(st.st_mtime)}_{st.st_size}_{w}.jpg")
    if not os.path.exists(p):
        im = Image.open(src)
        im.draft("RGB", (w, w * 2))  # JPEG sources decode smaller straight away
        im = im.convert("RGB")
        im.thumbnail((w, w * 2), Image.LANCZOS, reducing_gap=3.0)
        tmp = f"{p}.{os.getpid()}.part"
        im.save(tmp, "JPEG", quality=88)
        os.replace(tmp, p)
    return p


try:
    from aiohttp import web
    from server import PromptServer

    @PromptServer.instance.routes.get("/ghostai_krea2v2/results")
    async def _g2x_results(request):
        try:
            return web.json_response(list_results(request.query.get("prefix", "")))
        except Exception as e:
            return web.Response(status=400, text=str(e))

    @PromptServer.instance.routes.get("/ghostai_krea2v2/thumb")
    async def _g2x_thumb(request):
        try:
            q = request.query
            # decoding a big PNG takes a moment: off the event loop, so the server stays responsive
            p = await asyncio.get_running_loop().run_in_executor(
                None, thumb_path, q.get("filename", ""), q.get("w", 320), q.get("subfolder", ""), q.get("type", "output"))
            # i=1: the caller's URL changes whenever the file does, so the browser may keep it for good; otherwise it
            # asks again each time and gets a quick "not modified" while the image is unchanged
            cc = "max-age=31536000, immutable" if q.get("i") == "1" else "no-cache"
            return web.FileResponse(p, headers={"Cache-Control": cc})
        except Exception as e:
            return web.Response(status=404, text=str(e))

    @PromptServer.instance.routes.get("/ghostai_krea2v2/clean")
    async def _g2x_clean(request):
        """A saved PNG without its metadata (Download with "Remove metadata" on). ?probe=1: is this route here?"""
        q = request.query
        if q.get("probe"):
            return web.Response(text="ok")
        try:
            path = photo_file(q.get("filename", ""), q.get("subfolder", ""), q.get("type", "output"))
            if not path.lower().endswith(".png"):
                raise ValueError("only PNG")
            src = open(path, "rb")
        except Exception as e:
            return web.Response(status=404, text=str(e))
        with src:
            name = re.sub(r"[^A-Za-z0-9._\-]", "_", q.get("filename", ""))
            how = "attachment" if q.get("dl") == "1" else "inline"
            res = web.StreamResponse(headers={"Content-Type": "image/png", "Cache-Control": "no-store", "Content-Disposition": f'{how}; filename="{name}"'})
            await res.prepare(request)
            loop, parts, end = asyncio.get_running_loop(), photo_chunks(src, True), object()
            buf = bytearray()
            while (b := await loop.run_in_executor(None, next, parts, end)) is not end:
                buf += b
                if len(buf) >= 1 << 20:
                    await res.write(bytes(buf)); buf.clear()
            await res.write(bytes(buf))
            await res.write_eof()
        return res

    @PromptServer.instance.routes.get("/ghostai_krea2v2/results_zip")
    async def _g2x_results_zip(request):
        loop = asyncio.get_running_loop()
        try:
            files = await loop.run_in_executor(None, zip_files, request.query.get("prefix", ""))
        except Exception as e:
            return web.Response(status=400, text=str(e))
        if not files:
            return web.Response(status=404, text="no photos yet")
        name = f"ghost_krea2_photos_{time.strftime('%Y-%m-%d')}.zip"
        res = web.StreamResponse(headers={"Content-Type": "application/zip", "Cache-Control": "no-store",
                                          "Content-Disposition": f'attachment; filename="{name}"'})
        await res.prepare(request)
        parts, end = zip_stream(files, request.query.get("clean") == "1"), object()
        # reading the photos happens off the event loop, so a running generation and the page stay responsive
        while (b := await loop.run_in_executor(None, next, parts, end)) is not end:
            if b:
                await res.write(b)
        await res.write_eof()
        return res

    @PromptServer.instance.routes.post("/ghostai_krea2v2/results_delete")
    async def _g2x_results_delete(request):
        data = await request.json()
        try:
            names = data.get("filenames")
            if isinstance(names, list):   # "Delete all": the files the panel lists, each checked like a single delete
                done, failed = [], []
                for f in names[:2000]:
                    try:
                        fn, sf = (f.get("filename", ""), f.get("subfolder", "")) if isinstance(f, dict) else (str(f), "")
                        delete_result(data.get("prefix", ""), fn, sf); done.append(fn)
                    except Exception:
                        failed.append(f)
                return web.json_response({"deleted": done, "failed": failed})
            return web.json_response(delete_result(data.get("prefix", ""), data.get("filename", ""), data.get("subfolder", "")))
        except Exception as e:
            return web.Response(status=400, text=str(e))
except Exception as e:  # no server (tests)
    print(f"[GhostAI Krea2] results routes not registered: {e}")


NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}
