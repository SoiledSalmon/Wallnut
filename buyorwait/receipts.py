"""Bounded receipt decoding and on-device OCR. No network fallback."""
import asyncio
import sys
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024


def decode_receipt(data, mime):
    if mime not in ('image/png', 'image/jpeg'):
        raise ValueError('Choose a PNG or JPEG receipt.')
    try:
        with Image.open(BytesIO(data), formats=['PNG', 'JPEG']) as image:
            if image.get_format_mimetype() != mime:
                raise ValueError('Image type does not match its contents.')
            if image.width * image.height > 12_000_000 or getattr(image, 'n_frames', 1) != 1:
                raise ValueError('Use one still image up to 12 megapixels.')
            clean = ImageOps.exif_transpose(image).convert('RGB')
            clean.thumbnail((2400, 2400))
            if max(clean.size)<800:
                clean = clean.resize((clean.width*2,clean.height*2))
            output = BytesIO()
            clean.save(output, format='PNG')
            return output.getvalue()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValueError('Cannot read this image. Try a clear photo or enter the details manually.') from None


async def read_receipt(png):
    if sys.platform != 'win32':
        proc = await asyncio.create_subprocess_exec('tesseract','stdin','stdout','--psm','6',
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            text, _ = await proc.communicate(png)
            if proc.returncode:
                raise RuntimeError('OCR unavailable')
            return text.decode('utf8')[:8000]
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError('No local OCR language available')
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png)
    await writer.store_async()
    writer.detach_stream()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    return '\n'.join(line.text for line in result.lines)[:8000]
