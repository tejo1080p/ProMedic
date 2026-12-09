"""Generate 3 synthetic sample prescriptions (no real patient data) into app/ui/static/samples/.

1. clear.jpg  - neat handwriting, good photo.
2. messy.jpg  - rushed handwriting (per-letter jitter), tilted, noisy, uneven light.
3. blurry.jpg - same content, out of focus and dark; the capture check should ask for a retake.

Fonts are Windows handwriting fonts used only to render these demo images. Usage: python -m scripts.make_samples
"""

import pathlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = pathlib.Path("app/ui/static/samples")
FONTS = pathlib.Path("C:/Windows/Fonts")
W, H = 1100, 1500
INK = (28, 40, 120)

CONTENT = {
    "clear": {
        "clinic": "SUNRISE FAMILY CLINIC",
        "sub": "Dr. Anita Rao, MBBS, MD  |  Reg. No. 48213  |  Pune",
        "date": "Date: 08/12/2026",
        "patient": "Patient: Demo Patient   Age: 34   Sex: F",
        "lines": [
            "Tab. Augmentin 625   1-0-1   x 5 days",
            "Tab. Pantocid 40   OD  before food  x 10 days",
            "Tab. Dolo 650   SOS  (fever)",
            "Syp. Ascoril LS   5 ml  TDS  x 5 days",
            "Tab. Cetzine 10   HS  x 7 days",
        ],
        "font": "Inkfree.ttf",
        "size": 46,
        "jitter": 1.0,
        "tilt": 0.5,
        "noise": 6,
        "blur": 0.0,
        "dark": 1.0,
    },
    "messy": {
        "clinic": "CITY CARE HOSPITAL",
        "sub": "Dr. R. K. Mehta, Consultant Physician  |  Reg. 21877  |  Nagpur",
        "date": "Date: 05/12/2026",
        "patient": "Patient: Demo Patient   Age: 52   Sex: M",
        "lines": [
            "Tab. Telma 40   1-0-0   x 30 days",
            "Tab. Glycomet 500   1-0-1   after food",
            "Tab. Ecosprin 75   0-0-1",
            "Cap. Omez 20   OD  empty stomach  x 14 d",
            "Tab. Azithral 500   OD  x 3 days",
        ],
        "font": "Inkfree.ttf",
        "size": 44,
        "jitter": 4.2,
        "tilt": -4.5,
        "noise": 16,
        "blur": 0.6,
        "dark": 0.9,
    },
    "blurry": {
        "clinic": "GREEN CROSS CLINIC",
        "sub": "Dr. S. Iyer, MBBS  |  Reg. 90311  |  Chennai",
        "date": "Date: 02/12/2026",
        "patient": "Patient: Demo Patient   Age: 41   Sex: M",
        "lines": ["Tab. Dolo 650   1-1-1   x 3 days", "Tab. Montair LC   HS   x 7 days", "Syp. Digene   10 ml  SOS"],
        "font": "Inkfree.ttf",
        "size": 46,
        "jitter": 1.5,
        "tilt": 2.0,
        "noise": 10,
        "blur": 7.5,
        "dark": 0.42,
    },
}


def render(name: str, spec: dict, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    img = Image.new("RGB", (W, H), (246, 243, 232))
    d = ImageDraw.Draw(img)
    head = ImageFont.truetype(str(FONTS / "arialbd.ttf"), 44)
    small = ImageFont.truetype(str(FONTS / "arial.ttf"), 26)
    d.text((W // 2, 90), spec["clinic"], font=head, fill=(20, 80, 90), anchor="mm")
    d.text((W // 2, 150), spec["sub"], font=small, fill=(60, 60, 60), anchor="mm")
    d.line([(60, 185), (W - 60, 185)], fill=(20, 80, 90), width=3)
    d.text((70, 215), spec["patient"], font=small, fill=(40, 40, 40))
    d.text((W - 70, 215), spec["date"], font=small, fill=(40, 40, 40), anchor="ra")
    d.text((70, 330), "Rx", font=ImageFont.truetype(str(FONTS / "timesbi.ttf"), 90), fill=(20, 80, 90))
    ImageFont.truetype(str(FONTS / spec["font"]), spec["size"])
    y = 450
    for line in spec["lines"]:
        x = 150 + rng.normal(0, 4 * spec["jitter"])
        for ch in line:
            dy = rng.normal(0, 2.2 * spec["jitter"])
            size_jit = int(spec["size"] + rng.normal(0, 1.5 * spec["jitter"]))
            f = ImageFont.truetype(str(FONTS / spec["font"]), max(30, size_jit))
            d.text((x, y + dy), ch, font=f, fill=INK)
            x += d.textlength(ch, font=f) * (1 + rng.normal(0, 0.02 * spec["jitter"]))
        y += 120 + rng.normal(0, 6 * spec["jitter"])
    d.line([(W - 420, H - 160), (W - 80, H - 160)], fill=(60, 60, 60), width=2)
    d.text((W - 250, H - 130), "Signature", font=small, fill=(90, 90, 90), anchor="mm")
    # paper texture, uneven lighting, noise
    arr = np.asarray(img).astype(np.float32)
    gx = np.linspace(0.88, 1.06, W)[None, :, None]
    gy = np.linspace(0.95, 1.03, H)[:, None, None]
    arr *= gx * gy * spec["dark"]
    arr += rng.normal(0, spec["noise"], arr.shape)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    # desk background and tilt, like a phone photo
    canvas = Image.new("RGB", (W + 160, H + 160), (92, 74, 58))
    canvas.paste(img, (80, 80))
    canvas = canvas.rotate(spec["tilt"], resample=Image.BICUBIC, expand=False, fillcolor=(92, 74, 58))
    if spec["blur"]:
        canvas = canvas.filter(ImageFilter.GaussianBlur(spec["blur"]))
    return canvas


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for i, (name, spec) in enumerate(CONTENT.items()):
        render(name, spec, seed=10 + i).save(OUT / f"{name}.jpg", quality=90)
        print("wrote", OUT / f"{name}.jpg")


if __name__ == "__main__":
    main()
