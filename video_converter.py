import shutil
import subprocess
import uuid
from pathlib import Path

import imageio_ffmpeg

SUPPORTED_VIDEO_EXTENSIONS = {
    ".mp4", ".webm", ".ogg", ".mov", ".avi", ".mkv",
    ".flv", ".wmv", ".3gp", ".m4v", ".mpeg", ".mpg", ".ts"
}

MAX_OUTPUT_SIZE = 5 * 1024 * 1024 * 1024


def convert_to_mp4(source_path, output_dir):
    source = Path(source_path)
    output_dir = Path(output_dir)

    if source.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
        raise ValueError("Unsupported video format.")

    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"{uuid.uuid4().hex}.mp4"

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    command = [
        ffmpeg, "-y", "-i", str(source),
        "-map", "0:v:0", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "23", "-c:a", "aac",
        "-movflags", "+faststart", str(output)
    ]

    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=7200
        )

        if not output.exists() or output.stat().st_size == 0:
            raise ValueError("Video conversion produced no output.")

        if output.stat().st_size > MAX_OUTPUT_SIZE:
            raise ValueError("Converted video exceeds the 5 GB limit.")

        return output

    except Exception:
        output.unlink(missing_ok=True)
        raise
