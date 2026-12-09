"""Testes de image_ops com imagens sintéticas (arrays numpy).

Em vez de usar prints reais do jogo, desenhamos um retângulo branco num
fundo preto: como fomos nós que desenhamos, sabemos exatamente onde ele
está e qual tamanho tem.
"""
import cv2  # type: ignore
import numpy as np

import image_ops
from image_ops import (
    crop_fixed_region,
    extract_balloon_text,
    find_balloon_rect,
    find_contours_from_grayscale,
)


def make_image_with_rect(x, y, width, height, img_w=600, img_h=200):
    """Imagem preta (grayscale) com um retângulo branco preenchido."""
    image = np.zeros((img_h, img_w), dtype=np.uint8)
    cv2.rectangle(image, (x, y), (x + width - 1, y + height - 1), 255, -1)
    return image


def test_crop_fixed_region_returns_expected_slice():
    image = np.arange(100, dtype=np.uint8).reshape(10, 10)

    crop = crop_fixed_region(image, y1=2, y2=5, x1=3, x2=7)

    assert crop.shape == (3, 4)
    assert crop[0, 0] == image[2, 3]
    assert crop[-1, -1] == image[4, 6]


def test_find_contours_from_grayscale_finds_single_white_rect():
    image = make_image_with_rect(50, 40, 250, 60)

    contours, thresh_img = find_contours_from_grayscale(
        image, thresh_val=150, max_val=255
    )

    assert len(contours) == 1
    assert set(np.unique(thresh_img)) == {0, 255}


def test_find_contours_from_grayscale_ignores_gray_below_threshold():
    image = np.full((100, 100), 100, dtype=np.uint8)

    contours, _thresh_img = find_contours_from_grayscale(
        image, thresh_val=150, max_val=255
    )

    assert len(contours) == 0


def test_find_balloon_rect_returns_rect_within_size_range():
    image = make_image_with_rect(50, 40, 250, 60)
    contours, _ = find_contours_from_grayscale(image, 150, 255)

    rect = find_balloon_rect(contours, w_min=220, w_max=300, h_min=45, h_max=80)

    assert rect == (50, 40, 250, 60)


def test_find_balloon_rect_ignores_rect_too_small():
    image = make_image_with_rect(50, 40, 100, 30)
    contours, _ = find_contours_from_grayscale(image, 150, 255)

    rect = find_balloon_rect(contours, w_min=220, w_max=300, h_min=45, h_max=80)

    assert rect is None


def test_find_balloon_rect_ignores_rect_too_large():
    image = make_image_with_rect(10, 10, 400, 150)
    contours, _ = find_contours_from_grayscale(image, 150, 255)

    rect = find_balloon_rect(contours, w_min=220, w_max=300, h_min=45, h_max=80)

    assert rect is None


def test_find_balloon_rect_returns_none_without_contours():
    assert find_balloon_rect([], 220, 300, 45, 80) is None


def test_find_balloon_rect_picks_the_balloon_among_other_shapes():
    image = make_image_with_rect(50, 40, 250, 60)
    # um "ruído" pequeno em outro canto da imagem
    cv2.rectangle(image, (450, 150), (470, 170), 255, -1)
    contours, _ = find_contours_from_grayscale(image, 150, 255)

    rect = find_balloon_rect(contours, w_min=220, w_max=300, h_min=45, h_max=80)

    assert rect == (50, 40, 250, 60)


def test_extract_balloon_text_runs_ocr_on_the_rect_crop(monkeypatch):
    image = make_image_with_rect(50, 40, 250, 60)
    received = []

    def fake_image_to_string(crop):
        received.append(crop)
        return "SOMETHING!\n"

    # troca o Tesseract por um dublê: o teste não depende dele instalado
    monkeypatch.setattr(
        image_ops.pytesseract, "image_to_string", fake_image_to_string
    )

    text = extract_balloon_text(image, (50, 40, 250, 60))

    assert text == "SOMETHING!\n"
    assert len(received) == 1
    assert received[0].shape == (60, 250)
    assert (received[0] == 255).all()
