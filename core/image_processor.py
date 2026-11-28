"""ImageProcessor: checks and prepares uploaded photos (Image Processing module)."""
from pathlib import Path

import cv2
import numpy as np

ALLOWED_EXTENSIONS = [".png", ".jpg", ".jpeg"]
MAX_BYTES = 10 * 1024 * 1024      # 10 MB
MIN_SIDE = 200                    # pixels
BLUR_THRESHOLD = 60.0             # sharpness score; lower means blurrier
DARK_THRESHOLD = 40               # average brightness (0-255)
BRIGHT_THRESHOLD = 225


class ImageProcessor:
    def __init__(self, max_side=512):
        self.max_side = max_side      # photos are shrunk so their longest side is at most this

    def validate_file(self, filename, data):
        """Check the file type, the size, and that it really opens as an image.

        Returns three things: ok (True/False), a message, and the image (or None).
        """
        extension = Path(filename).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            return False, f"{filename}: only PNG or JPEG photos are accepted.", None
        if len(data) > MAX_BYTES:
            return False, f"{filename}: file is larger than 10 MB.", None

        raw_bytes = np.frombuffer(data, np.uint8)
        image = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
        if image is None:
            return False, f"{filename}: the file could not be opened as an image.", None
        return True, f"{filename}: file accepted.", image

    def check_quality(self, image, original_size=None):
        """Measure sharpness, brightness, and size, and list any problems.

        Sharpness is measured on the resized photo so photos from different cameras are
        compared at the same scale. original_size (width, height) is used for the size check.
        """
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())    # how much the edges change
        brightness = float(gray.mean())

        if original_size is None:
            width = gray.shape[1]
            height = gray.shape[0]
        else:
            width = original_size[0]
            height = original_size[1]

        issues = []
        if sharpness < BLUR_THRESHOLD:
            issues.append("The photo looks blurry. Hold the camera steady and tap to focus.")
        if brightness < DARK_THRESHOLD:
            issues.append("The photo is too dark. Use daylight or a bright room.")
        elif brightness > BRIGHT_THRESHOLD:
            issues.append("The photo is overexposed. Avoid direct flash or glare.")
        if min(height, width) < MIN_SIDE:
            issues.append(f"The photo is too small ({width}x{height}). Use at least {MIN_SIDE} pixels per side.")

        return {"ok": len(issues) == 0, "issues": issues, "sharpness": round(sharpness, 1),
                "brightness": round(brightness, 1), "width": width, "height": height}

    def resize_image(self, image):
        """Shrink the photo so its longest side is at most max_side, keeping its shape."""
        height = image.shape[0]
        width = image.shape[1]
        scale = self.max_side / max(height, width)
        if scale >= 1:              # already small enough
            return image
        new_size = (round(width * scale), round(height * scale))
        return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)

    def dominant_colors(self, image, k=5):
        """The main colors in the photo, as a list of (hex color, share of the photo).

        Shown to the user to help them answer the color question.
        """
        # Group the pixels into k color clusters (k-means).
        small = cv2.resize(image, (96, 96))
        pixels = small.reshape(-1, 3).astype(np.float32)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
        cv2.setRNGSeed(7)            # same result every time
        _, labels, centers = cv2.kmeans(pixels, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
        counts = np.bincount(labels.flatten(), minlength=k) / len(labels)

        # Merge clusters that are almost the same color (for example two skin tones).
        # Go from the biggest cluster to the smallest.
        merged = []
        biggest_first = np.argsort(-counts)
        for index in biggest_first:
            center = centers[index]
            found_similar = False
            for item in merged:
                distance = np.linalg.norm(item["center"] - center)
                if distance < 30:
                    item["share"] += counts[index]
                    found_similar = True
                    break
            if not found_similar:
                merged.append({"center": center, "share": counts[index]})

        # Sort by share, biggest first. Sorting tuples compares the first item, then the second;
        # the position keeps equal shares in their original order.
        order = []
        for position in range(len(merged)):
            order.append((-merged[position]["share"], position))
        order.sort()

        colors = []
        for negative_share, position in order:
            item = merged[position]
            blue = int(item["center"][0])          # OpenCV stores colors as blue, green, red
            green = int(item["center"][1])
            red = int(item["center"][2])
            hex_color = f"#{red:02x}{green:02x}{blue:02x}"
            colors.append((hex_color, round(float(item["share"]), 3)))
        return colors

    def process(self, filename, data):
        """Full pipeline used by the UI: validate, resize, check quality, find colors."""
        ok, message, image = self.validate_file(filename, data)
        if not ok:
            return {"ok": False, "issues": [message]}

        resized = self.resize_image(image)
        original_size = (image.shape[1], image.shape[0])
        result = self.check_quality(resized, original_size=original_size)
        result["image"] = resized
        result["colors"] = self.dominant_colors(resized)
        return result
