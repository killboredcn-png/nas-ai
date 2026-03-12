#!/usr/bin/env python3
"""处理 logo 图片：垂直居中并调整到合适尺寸"""
from PIL import Image
from pathlib import Path

LOGO_PATH = Path(__file__).parent.parent / "frontend/src/assets/logo.png"
OUTPUT_SIZE = 256  # 适合 favicon、页面 logo 的通用尺寸


def process_logo():
    img = Image.open(LOGO_PATH).convert("RGBA")
    w, h = img.size

    # 1. 裁剪透明边距，获取实际内容边界
    bbox = img.getbbox()
    if bbox is None:
        print("图片完全透明")
        return
    left, top, right, bottom = bbox
    content_w = right - left
    content_h = bottom - top

    # 裁剪出内容区域
    cropped = img.crop(bbox)

    # 2. 创建正方形画布，将内容垂直和水平居中
    canvas_size = max(content_w, content_h)
    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))

    # 居中粘贴
    paste_x = (canvas_size - content_w) // 2
    paste_y = (canvas_size - content_h) // 2
    canvas.paste(cropped, (paste_x, paste_y), cropped)

    # 3. 缩放到目标尺寸
    final = canvas.resize((OUTPUT_SIZE, OUTPUT_SIZE), Image.Resampling.LANCZOS)

    # 保存
    final.save(LOGO_PATH, "PNG", optimize=True)
    print(f"处理完成: {LOGO_PATH}")
    print(f"  原始: {w}x{h} -> 裁剪后: {content_w}x{content_h} -> 最终: {OUTPUT_SIZE}x{OUTPUT_SIZE}")


if __name__ == "__main__":
    process_logo()
