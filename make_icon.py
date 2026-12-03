"""Generate assets/icon.png for the PDF Searchable Tool."""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SIZE = 1024
SS = 3
W = SIZE * SS
OUT = Path(__file__).resolve().parent / "assets" / "icon.png"


def s(v):
    return int(round(v * SS))


def gradient(top, bottom):
    img = Image.new("RGB", (W, W))
    draw = ImageDraw.Draw(img)
    for y in range(W):
        t = y / (W - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (W, y)], fill=color)
    return img.convert("RGBA")


def rounded_mask(radius):
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=s(radius), fill=255)
    return mask


def sparkle(draw, cx, cy, outer, inner, fill):
    points = []
    for i in range(8):
        angle = -90 + i * 45
        radius = outer if i % 2 == 0 else inner
        points.append((s(cx + radius * math.cos(math.radians(angle))),
                       s(cy + radius * math.sin(math.radians(angle)))))
    draw.polygon(points, fill=fill)


def build():
    icon = gradient((30, 58, 138), (109, 40, 217))

    # soft glow behind the page
    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle(
        [s(250), s(220), s(690), s(770)], radius=s(36), fill=(8, 15, 60, 110)
    )
    icon.alpha_composite(glow.filter(ImageFilter.GaussianBlur(s(26))))

    # page
    page = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    pd = ImageDraw.Draw(page)
    pd.rounded_rectangle([s(250), s(210), s(690), s(760)], radius=s(36), fill=(255, 255, 255, 255))
    icon.alpha_composite(page)

    # folded corner
    fold = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(fold).polygon(
        [(s(612), s(210)), (s(690), s(210)), (s(690), s(288))], fill=(203, 213, 225, 255)
    )
    icon.alpha_composite(fold)
    ImageDraw.Draw(icon).line(
        [(s(612), s(210)), (s(690), s(288))], fill=(148, 163, 184, 255), width=s(4)
    )

    # text lines on the page
    draw = ImageDraw.Draw(icon)
    bars = [
        (300, 330, 640, (147, 197, 253)),
        (300, 395, 610, (191, 219, 254)),
        (300, 460, 640, (147, 197, 253)),
        (300, 525, 560, (191, 219, 254)),
        (300, 590, 600, (147, 197, 253)),
    ]
    for x0, y0, x1, color in bars:
        draw.rounded_rectangle([s(x0), s(y0), s(x1), s(y0 + 26)], radius=s(13), fill=color + (255,))

    # magnifier handle
    draw.line([(s(795), s(755)), (s(905), s(865))], fill=(30, 58, 138, 255), width=s(66))
    draw.line([(s(795), s(755)), (s(905), s(865))], fill=(255, 255, 255, 255), width=s(44))
    for cx, cy in ((795, 755), (905, 865)):
        draw.ellipse([s(cx - 22), s(cy - 22), s(cx + 22), s(cy + 22)], fill=(255, 255, 255, 255))

    # lens shadow
    shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse(
        [s(552), s(520), s(852), s(820)], fill=(8, 15, 60, 120)
    )
    icon.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(s(18))))

    # lens
    draw = ImageDraw.Draw(icon)
    draw.ellipse([s(550), s(510), s(850), s(810)], fill=(191, 219, 254, 120))
    draw.ellipse([s(550), s(510), s(850), s(810)], outline=(255, 255, 255, 255), width=s(28))

    # sparkles
    sparkle(draw, 590, 455, 55, 14, (250, 204, 21, 255))
    draw.ellipse([s(520), s(402), s(544), s(426)], fill=(253, 224, 71, 255))

    icon.putalpha(rounded_mask(220))
    return icon.resize((SIZE, SIZE), Image.LANCZOS)


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    build().save(OUT, "PNG")
    print(f"Wrote {OUT}")
