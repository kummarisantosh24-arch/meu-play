import numpy as np
from PIL import Image, ImageDraw, ImageFont

# MEU PLAY OFFICIAL AD
WIDTH, HEIGHT = 1920, 1080
FPS = 24
DURATION = 60

# MEU PLAY RED BRANDING
RED = (255, 0, 59)
BLACK = (10, 5, 8)
WHITE = (255, 255, 255)

# Advertisement scenes
screens = [
    (0, 7, [
        "MEU PLAY",
        "Ab Entertainment Ka Future Badalega!"
    ]),
    (7, 16, [
        "ENTERTAINMENT FOR EVERYONE",
        "Movies | Music | Gaming | Sports"
    ]),
    (16, 25, [
        "NEXT-GEN TECHNOLOGY",
        "Voice-Controlled Scrolling!",
        "Control your videos with your voice."
    ]),
    (25, 34, [
        "DIRECT DEVICE DOWNLOAD",
        "Save videos directly into Gallery & Files!"
    ]),
    (34, 42, [
        "TOTAL CONTROL",
        "Like | Share | Watch Later",
        "Private Mode & More"
    ]),
    (42, 50, [
        "SMART CREATOR HUB",
        "AI Tools | Analytics Dashboard",
        "Create. Upload. Grow."
    ]),
    (50, 56, [
        "MEU PLAY",
        "Aapki Nayi Digital Duniya!"
    ]),
    (56, 60, [
        "MEU PLAY",
        "Founder: K. Santosh (SK Creator)",
        "Instagram: @soft__coders",
        "meu-tube.onrender.com"
    ])
]

# Font setup
FONT_PATH = "C:/Windows/Fonts/arialbd.ttf"

def make_text_image(lines):
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    try:
        title_font = ImageFont.truetype(FONT_PATH, 85)
        subtitle_font = ImageFont.truetype(FONT_PATH, 48)
    except OSError:
        title_font = ImageFont.load_default()
        subtitle_font = ImageFont.load_default()

    total_height = 0
    spacing = 35

    fonts = [
        title_font if i == 0 else subtitle_font
        for i in range(len(lines))
    ]

    for line, font in zip(lines, fonts):
        bbox = draw.textbbox((0, 0), line, font=font)
        total_height += bbox[3] - bbox[1] + spacing

    y = (HEIGHT - total_height) // 2

    for i, line in enumerate(lines):
        font = fonts[i]
        bbox = draw.textbbox((0, 0), line, font=font)

        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]

        x = (WIDTH - text_width) // 2

        color = RED if i == 0 else WHITE

        draw.text(
            (x, y),
            line,
            font=font,
            fill=color,
            stroke_width=1,
            stroke_fill=BLACK
        )

        y += text_height + spacing

    return np.array(img)


def main():
    try:
        from moviepy import ColorClip, ImageClip, CompositeVideoClip
    except ImportError as exc:
        raise ImportError(
            "moviepy is required. Install it with: pip install moviepy"
        ) from exc

    background = ColorClip(
        size=(WIDTH, HEIGHT),
        color=BLACK,
        duration=DURATION
    )
    clips = [background]

    for start, end, lines in screens:
        image = make_text_image(lines)
        text_clip = (
            ImageClip(image)
            .with_start(start)
            .with_duration(end - start)
            .with_position("center")
        )
        clips.append(text_clip)

    video = CompositeVideoClip(
        clips,
        size=(WIDTH, HEIGHT)
    ).with_duration(DURATION)

    video.write_videofile(
        "MEU_PLAY_OFFICIAL_AD.mp4",
        fps=FPS,
        codec="libx264",
        audio=False
    )
    print("MEU PLAY OFFICIAL AD CREATED SUCCESSFULLY!")


if __name__ == "__main__":
    main()