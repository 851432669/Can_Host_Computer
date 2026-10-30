"""离线生成原极光的两套配色、Logo 轮廓及柔光；运行时只需 Qt PNG 解码。"""
from io import BytesIO
from pathlib import Path
import sys
import json
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageChops, ImageFilter, ImageOps
from logo_outline import outline_logo


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Local/CanPython_Local'))
from app.gui.opening_palette import PALETTES
TARGET = ROOT / 'Local/CanPython_Local/app/gui/assets/opening_frames.dat'
with ZipFile(TARGET) as archive:
    entries = {name: archive.read(name) for name in archive.namelist()}


def png(image):
    output = BytesIO()
    image.save(output, format='PNG')
    return output.getvalue()


source = Image.open(BytesIO(entries['background.png'])).convert('RGBA')
luma = source.convert('RGB').convert('L', (.2126, .7152, .0722, 0))
for key, palette in PALETTES.items():
    image = ImageOps.colorize(luma, palette.background, palette.aurora).convert('RGBA')
    image.putalpha(source.getchannel('A'))
    entries['background_' + key + '.png'] = png(image)

alpha = Image.open(BytesIO(entries['logo.png'])).convert('RGBA').getchannel('A')
entries['logo.json'] = json.dumps(outline_logo(Image.open(BytesIO(entries['logo.png'])))).encode('utf-8')
rim = ImageChops.subtract(alpha, alpha.filter(ImageFilter.MinFilter(3)))
padded = Image.new('L', (alpha.width + 200, alpha.height + 200))
padded.paste(alpha, (100, 100))
glow = padded.filter(ImageFilter.GaussianBlur(18))
for name, mask in [('logo_rim', rim), ('logo_glow', glow)]:
    image = Image.new('RGBA', mask.size, 'white')
    image.putalpha(mask)
    entries[name + '.png'] = png(image)

# 先在内存完成整个资源包，再更新同一任务工作目录内的两版，保留原图与矢量字标。
output = BytesIO()
with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
    for name, data in entries.items():
        archive.writestr(name, data)
data = output.getvalue()
for project in ['Local/CanPython_Local', 'Cloud/CanPython_Cloud']:
    (ROOT / project / 'app/gui/assets/opening_frames.dat').write_bytes(data)
print('mirrored palettes and lighting assets:', len(data), 'bytes')
