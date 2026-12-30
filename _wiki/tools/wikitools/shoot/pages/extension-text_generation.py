"""The text_generation extension: the sections of the MetaViewer that its plugins fill, on pictures that hold what NovelAI,
the Stable Diffusion WebUI and ComfyUI write into theirs."""

import json
import shutil

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from wikitools.shoot import apart, photos
from wikitools.shoot.app import App

SHOTS = ["ext_text_novelai", "ext_text_webui", "ext_text_comfyui"]
FOLDER = photos.ROOT / "Generated"  # the source folder of this page alone
PHOTO, SIDE = 1429, 832  # two arctic foxes, which the prompts tell of; px of the pictures
PROMPT = "two arctic foxes, snow, winter, soft light, masterpiece"
NEGATIVE = "blurry, low quality, text, watermark"
SEED = 1839204756
NOVELAI = {"prompt": PROMPT, "steps": 28, "height": 832, "width": 1216, "scale": 5.0, "seed": SEED, "sampler": "k_euler_ancestral", "noise_schedule": "karras", "uc": NEGATIVE}
WEBUI = f"{PROMPT}\nNegative prompt: {NEGATIVE}\nSteps: 28, Sampler: Euler a, Schedule type: Automatic, CFG scale: 7, Seed: {SEED}, Size: 1216x832, Model: sd_xl_base_1.0"
COMFYUI = {
    "3": {
        "class_type": "KSampler",
        "inputs": {"seed": SEED, "steps": 28, "cfg": 7.0, "sampler_name": "euler", "scheduler": "normal", "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]},
    },
    "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd_xl_base_1.0.safetensors"}},
    "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 1216, "height": 832, "batch_size": 1}},
    "6": {"class_type": "CLIPTextEncode", "inputs": {"text": PROMPT, "clip": ["4", 1]}},
    "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["4", 1]}},
}
WORKFLOW = {"version": 0.4, "nodes": [{"id": int(n), "type": node["class_type"]} for n, node in COMFYUI.items()], "links": []}
WRITTEN = {  # the texts each program puts into a PNG
    "novelai": {"Comment": json.dumps(NOVELAI)},
    "webui": {"parameters": WEBUI},
    "comfyui": {"prompt": json.dumps(COMFYUI), "workflow": json.dumps(WORKFLOW)},
}
SCROLLED = "webui"  # its prompt is among the last rows, out of sight at first
PLUGINS = ("parser:NovelAiImageParser", "parser:WebUiImageParser", "parser:ComfyUiParser", "key_value_panel:ComfyUiWorkflowPanelPlugin")


def generated() -> None:
    """FOLDER anew: a picture for each of WRITTEN, named after it."""
    shutil.rmtree(FOLDER, ignore_errors=True)
    FOLDER.mkdir(parents=True)
    picture = Image.open(photos.photo(PHOTO)).convert("RGB")
    picture.thumbnail((SIDE, SIDE), Image.LANCZOS)
    for name, texts in WRITTEN.items():
        info = PngInfo()
        for key, text in texts.items():
            info.add_text(key, text)
        picture.save(FOLDER / f"{name}.png", pnginfo=info)


def capture(app: App) -> None:
    if "gen_comfyui" in app.taken:
        return
    generated()
    with apart.only(app, FOLDER, PLUGINS, tuple(WRITTEN)):
        for name in WRITTEN:
            apart.section_shot_by_clicks(app, f"gen_{name}", FOLDER / f"{name}.png", name, to_end=name == SCROLLED)


def compose() -> None:
    for name in WRITTEN:
        apart.section_still(f"ext_text_{name}", f"gen_{name}")
