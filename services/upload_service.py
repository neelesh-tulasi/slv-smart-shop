import os
import uuid
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.utils import secure_filename

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB per image
MAX_IMAGE_DIMENSION = 1000  # px (mobile-optimized)
ALLOWED_IMAGE_EXTS = {"png", "jpg", "jpeg", "webp"}


def save_uploaded_file(file_storage, target_dir: str, allowed_extensions: set[str]) -> str | None:
    """Validate and safely store a general uploaded file (e.g., purchase bill PDF/photo)."""
    if not file_storage or not file_storage.filename:
        return None
    filename = secure_filename(file_storage.filename)
    if "." not in filename:
        raise ValueError("Uploaded file must have a valid extension.")
    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in allowed_extensions:
        raise ValueError(f"Unsupported file type: .{ext}")

    unique_name = f"{uuid.uuid4().hex}.{ext}"
    os.makedirs(target_dir, exist_ok=True)
    file_storage.save(os.path.join(target_dir, unique_name))
    return unique_name


def save_optimized_product_image(file_storage, target_dir: str) -> str | None:
    """
    Validate image extension, size (<=5 MB), and actual binary content via Pillow.
    Auto-orient EXIF, resize to max 1000px for mobile performance, and save as optimized WebP.
    Returns unique filename stored in target_dir.
    """
    if not file_storage or not file_storage.filename:
        return None

    filename = secure_filename(file_storage.filename)
    if "." not in filename:
        raise ValueError("Image file must have an extension (.jpg, .png, or .webp).")
    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise ValueError(f"Unsupported image type: .{ext}. Please upload JPG, PNG, or WebP.")

    # Check file size safely
    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size_bytes = stream.tell()
    stream.seek(0)
    if size_bytes == 0:
        raise ValueError("Uploaded image file is empty.")
    if size_bytes > MAX_IMAGE_BYTES:
        raise ValueError("Image is too large. Maximum allowed size is 5 MB per image.")

    # Verify actual image integrity (prevents disguised non-image files)
    try:
        img = Image.open(stream)
        img.verify()
        stream.seek(0)
        img = Image.open(stream)
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ValueError("Invalid or corrupted image file. Please choose a valid JPG, PNG, or WebP image.")

    # Respect phone camera orientation & resize for fast mobile loading
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        # Preserve transparency safely for WebP
        img = img.convert("RGBA")
    else:
        img = img.convert("RGB")

    img.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.Resampling.LANCZOS)

    os.makedirs(target_dir, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}.webp"
    dest_path = os.path.join(target_dir, unique_name)
    img.save(dest_path, format="WEBP", quality=82, method=4)
    return unique_name


def delete_stored_file(relative_static_path: str, static_root: str) -> None:
    """Safely remove an uploaded file inside static/uploads/ without path traversal."""
    if not relative_static_path or not relative_static_path.startswith("uploads/"):
        return
    full_path = os.path.normpath(os.path.join(static_root, relative_static_path))
    uploads_root = os.path.normpath(os.path.join(static_root, "uploads"))
    if full_path.startswith(uploads_root) and os.path.isfile(full_path):
        try:
            os.remove(full_path)
        except OSError:
            pass
