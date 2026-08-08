from io import BytesIO
import os
from pathlib import Path

import rawpy
import yaml
from PIL import Image as PilImage

IMAGE_SUFFIXES = {
    ".avif",
    ".bmp",
    ".gif",
    ".heic",
    ".jpeg",
    ".jpg",
    ".nef",
    ".png",
    ".tif",
    ".tiff",
    ".webp",
}
RAW_SUFFIXES = {".nef"}
STATE_FILE = Path(__file__).with_name("browser_state.yaml")


def find_images(directory: str | Path) -> list[Path]:
    """Return supported images in a selected folder, sorted by filename."""
    folder = Path(directory)
    try:
        return sorted(
            (path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES),
            key=lambda path: path.name.lower(),
        )
    except OSError:
        return []


def find_directories(directory: Path) -> list[Path]:
    """Return immediate child folders, ignoring folders the user cannot access."""
    try:
        return sorted((path for path in directory.iterdir() if path.is_dir()), key=lambda path: path.name.lower())
    except OSError:
        return []


def computer_roots() -> list[Path]:
    """Return Windows drive roots, with a portable fallback for other platforms."""
    if os.name == "nt":
        return [Path(f"{letter}:/") for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{letter}:/").exists()]
    return [Path("/")]


def is_raw_image(path: Path) -> bool:
    return path.suffix.lower() in RAW_SUFFIXES


def decode_raw_preview(path: Path) -> bytes:
    """Render a Nikon NEF to a compact JPEG preview."""
    with rawpy.imread(str(path)) as raw:
        pixels = raw.postprocess(use_camera_wb=True, half_size=True)
    image = PilImage.fromarray(pixels)
    image.thumbnail((1800, 1800))
    output = BytesIO()
    image.save(output, format="JPEG", quality=90)
    return output.getvalue()


def extract_embedded_jpeg(path: Path) -> bytes:
    """Return the JPEG preview embedded by the camera in a Nikon NEF."""
    with rawpy.imread(str(path)) as raw:
        thumbnail = raw.extract_thumb()
    if getattr(thumbnail.format, "name", "") != "JPEG":
        raise ValueError("This NEF does not contain an embedded JPEG preview.")
    return bytes(thumbnail.data)


def load_image_preview(path: Path, extract_embedded: bool) -> bytes:
    """Load a display-ready image into memory for instant viewer changes."""
    if not is_raw_image(path):
        return path.read_bytes()
    if extract_embedded:
        return extract_embedded_jpeg(path)
    return decode_raw_preview(path)


def load_last_directory() -> Path | None:
    """Read the last browsed folder from the app's YAML state file."""
    try:
        state = yaml.safe_load(STATE_FILE.read_text(encoding="utf-8")) or {}
        folder = Path(state["last_directory"])
        return folder if folder.is_dir() else None
    except (KeyError, OSError, TypeError, yaml.YAMLError):
        return None


def save_last_directory(folder: Path) -> None:
    """Store the last browsed folder in the app's YAML state file."""
    temporary_file = STATE_FILE.with_suffix(".tmp")
    temporary_file.write_text(yaml.safe_dump({"last_directory": str(folder)}), encoding="utf-8")
    temporary_file.replace(STATE_FILE)
