#!/usr/bin/env python3
"""将默认头像裁剪为正方形"""
import os
from PIL import Image

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AVATARS_DIR = os.path.join(PROJECT_ROOT, 'frontend', 'public')
SIZE = 256  # 输出正方形边长


def make_square(img_path: str) -> None:
    img = Image.open(img_path).convert('RGBA')
    w, h = img.size
    side = min(w, h)
    # 居中裁剪
    left = (w - side) // 2
    top = (h - side) // 2
    cropped = img.crop((left, top, left + side, top + side))
    # 缩放到目标尺寸
    resized = cropped.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    resized.save(img_path, 'PNG', optimize=True)
    print(f"已处理: {os.path.basename(img_path)} -> {SIZE}x{SIZE}")


if __name__ == '__main__':
    for name in ['default-user-avatar.png', 'default-model-avatar.png']:
        path = os.path.join(AVATARS_DIR, name)
        if os.path.exists(path):
            make_square(path)
        else:
            print(f"跳过（不存在）: {name}")
