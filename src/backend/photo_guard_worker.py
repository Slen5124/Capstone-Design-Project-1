"""Single-job decoder. Invoked with Python -I and no application environment."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import warnings


def image_quality(source):
    image = source.convert('L')
    image.thumbnail((512, 512))
    width, height = image.size
    pixels = list(image.tobytes())
    mean = sum(pixels) / len(pixels)
    laplacians = []
    for y in range(1, height - 1):
        row = y * width
        for x in range(1, width - 1):
            center = pixels[row + x]
            laplacians.append(4 * center - pixels[row + x - 1] - pixels[row + x + 1]
                             - pixels[row - width + x] - pixels[row + width + x])
    lap_mean = sum(laplacians) / len(laplacians) if laplacians else 0.0
    variance = (sum((value - lap_mean) ** 2 for value in laplacians) / len(laplacians)
                if laplacians else 0.0)
    extreme = sum(value <= 16 or value >= 245 for value in pixels) / len(pixels)
    return dict(algorithm='grayscale_laplacian_variance_v1', sample_max_side=512,
        sharpness_threshold=100.0, mean_luma_threshold=[40.0, 220.0],
        extreme_luma_cutoffs=[16, 245], extreme_luma_max_fraction=0.20,
        mean_input_luma=mean, sharpness_score=variance,
        extreme_luma_fraction=extreme, reasons=[])


def main():
    started = time.monotonic()
    if sys.platform == 'linux':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
        resource.setrlimit(resource.RLIMIT_FSIZE, (20 * 1024**2,) * 2)
        resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    elif os.environ.get('ALO_PHOTO_GUARD_DEV_CHILD') != '1':
        return 3
    from PIL import Image, ImageOps, ImageFile
    Image.MAX_IMAGE_PIXELS = 25_000_000
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    source, result, jpeg, expected, mode = sys.argv[1:]
    source, result, jpeg = Path(source), Path(result), Path(jpeg)
    try:
        if not 0 < source.stat().st_size <= 20 * 1024**2:
            return 2
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(source, formats=['JPEG', 'PNG', 'WEBP']) as image:
                fmt, width, height = image.format, image.width, image.height
                if (fmt not in {'JPEG', 'PNG', 'WEBP'} or (expected and fmt != expected)
                        or width * height > 25_000_000 or getattr(image, 'n_frames', 1) != 1):
                    return 2
                image.verify()
            with Image.open(source, formats=['JPEG', 'PNG', 'WEBP']) as image:
                image.load()
                quality = image_quality(image) if mode == 'quality' else None
                if mode in {'normalize', 'preview'}:
                    image = ImageOps.exif_transpose(image)
                    if mode == 'preview':
                        image.thumbnail((640, 640), Image.Resampling.LANCZOS)
                    # A new pixel-only image drops EXIF, ICC, comments and decoder metadata.
                    clean = Image.new('RGB', image.size, 'white')
                    if 'A' in image.getbands() or 'transparency' in image.info:
                        rgba = image.convert('RGBA')
                        clean.paste(rgba, mask=rgba.getchannel('A'))
                    else:
                        clean.paste(image.convert('RGB'))
                    clean.save(jpeg, format='JPEG', quality=80 if mode == 'preview' else 90)
        with source.open('rb') as stream:
            sha256 = hashlib.file_digest(stream, 'sha256').hexdigest()
        response = dict(format=fmt, width=width, height=height,
            elapsed_ms=round((time.monotonic() - started) * 1000, 2), sha256=sha256)
        if quality is not None:
            response['quality'] = quality
        result.write_text(json.dumps(response), encoding='utf-8')
        return 0
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        return 2


if __name__ == '__main__':
    sys.exit(main())
