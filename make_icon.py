"""生成应用图标与界面点缀小图。"""

from __future__ import annotations

import os

import numpy as np
from PIL import Image, ImageDraw


ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
os.makedirs(ASSETS, exist_ok=True)


def gradient(size: int = 1024):
    top = np.array([99, 102, 241], dtype=np.float32)
    bottom = np.array([67, 56, 202], dtype=np.float32)
    y = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, dtype=np.float32)[None, :]
    mix = (y * 0.65 + x * 0.35)[..., None]
    arr = top * (1 - mix) + bottom * mix
    return Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def make_icon() -> Image.Image:
    size = 1024
    base = gradient(size)
    base.putalpha(rounded_mask(size, 224))

    # 高光
    gloss = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    gd = ImageDraw.Draw(gloss)
    gd.polygon([(0, 0), (size, 0), (size, 260), (0, 560)], fill=(255, 255, 255, 26))
    gloss.putalpha(Image.composite(gloss.getchannel("A"), Image.new("L", (size, size), 0), rounded_mask(size, 224)))
    base = Image.alpha_composite(base, gloss)

    # 照片卡片
    card = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((186, 222, 838, 738), radius=64, fill=(255, 255, 255, 238))

    inner = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    idr = ImageDraw.Draw(inner)
    idr.rounded_rectangle((242, 278, 782, 682), radius=44, fill=(238, 240, 255, 255))

    # 山与太阳（裁剪在内框内）
    scene = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scene)
    sd.ellipse((370, 350, 458, 438), fill=(251, 191, 36, 255))
    sd.polygon(
        [(242, 682), (400, 470), (520, 600), (600, 520), (782, 682)],
        fill=(79, 70, 229, 255),
    )
    sd.polygon(
        [(242, 682), (360, 560), (470, 682)],
        fill=(129, 140, 248, 255),
    )
    clip = Image.new("L", (size, size), 0)
    ImageDraw.Draw(clip).rounded_rectangle((242, 278, 782, 682), radius=44, fill=255)
    inner.paste(scene, (0, 0), Image.composite(scene.getchannel("A"), Image.new("L", (size, size), 0), clip))

    card = Image.alpha_composite(card, inner)

    # 右下角转换徽标
    badge = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bd = ImageDraw.Draw(badge)
    bd.ellipse((636, 636, 908, 908), fill=(49, 46, 129, 255), outline=(255, 255, 255, 255), width=20)
    # 双向箭头
    bd.line([(702, 736), (836, 736)], fill=(255, 255, 255, 255), width=22)
    bd.polygon([(842, 736), (800, 712), (800, 760)], fill=(255, 255, 255, 255))
    bd.line([(842, 812), (708, 812)], fill=(255, 255, 255, 255), width=22)
    bd.polygon([(702, 812), (744, 788), (744, 836)], fill=(255, 255, 255, 255))

    base = Image.alpha_composite(base, card)
    base = Image.alpha_composite(base, badge)
    return base


def make_check() -> None:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.line([(14, 33), (27, 46), (50, 19)], fill=(255, 255, 255, 255), width=8, joint="curve")
    img.save(os.path.join(ASSETS, "check.png"))


def make_chevron() -> None:
    scale = 4
    size = 12 * scale
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.line(
        [(3 * scale, 4 * scale), (6 * scale, 7 * scale), (9 * scale, 4 * scale)],
        fill=(124, 131, 151, 255),
        width=2 * scale,
        joint="curve",
    )
    img.save(os.path.join(ASSETS, "chevron.png"))


def main() -> None:
    icon = make_icon()
    icon.save(os.path.join(ASSETS, "icon.png"))
    icon.resize((64, 64), Image.LANCZOS).save(os.path.join(ASSETS, "icon_64.png"))
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    icon.save(os.path.join(ASSETS, "icon.ico"), sizes=sizes)
    make_check()
    make_chevron()
    print("assets written:", os.listdir(ASSETS))


if __name__ == "__main__":
    main()
