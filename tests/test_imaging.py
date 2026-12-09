import cv2
import numpy as np
import pytest

from app.services import imaging


def _page(angle: float = 0.0) -> np.ndarray:
    img = np.full((1200, 900, 3), 235, np.uint8)
    for i in range(8):
        cv2.putText(
            img, f"Tab. Medicine {i} 500 1-0-1", (80, 200 + i * 110), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (40, 40, 120), 4
        )
    m = cv2.getRotationMatrix2D((450, 600), angle, 1.0)
    return cv2.warpAffine(img, m, (900, 1200), borderValue=(92, 74, 58))


def test_sharp_page_passes() -> None:
    assert imaging.check_quality(_page()).ok


def test_blur_is_rejected() -> None:
    q = imaging.check_quality(cv2.GaussianBlur(_page(), (0, 0), 12))
    assert not q.ok and any("blurry" in i for i in q.issues)


def test_dark_is_rejected() -> None:
    q = imaging.check_quality((_page() * 0.2).astype(np.uint8))
    assert not q.ok and any("dark" in i for i in q.issues)


@pytest.mark.parametrize("angle", [-6.0, 5.0])
def test_tilt_is_estimated(angle: float) -> None:
    assert (
        abs(imaging._estimate_tilt(cv2.cvtColor(_page(angle), cv2.COLOR_BGR2GRAY)) - (-angle)) < 1.5
        or abs(abs(imaging._estimate_tilt(cv2.cvtColor(_page(angle), cv2.COLOR_BGR2GRAY))) - abs(angle)) < 1.5
    )


def test_decode_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        imaging.decode_image(b"not an image")


def test_header_parse() -> None:
    h = imaging.parse_header("SUNRISE CLINIC\nDr. Anita Rao, MBBS\nDate: 08/12/2026")
    assert h["doctor"].startswith("Dr. Anita") and h["date"] == "08/12/2026"
