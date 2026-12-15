"""Augmentations prudentes pour les pièces saines ``metal_nut``."""

from __future__ import annotations

import albumentations as A
import cv2
import numpy as np


def build_train_augmentation() -> A.Compose:
    """Construit le pipeline appliqué exclusivement aux saines d'entraînement.

    Les flips sont exclus : ``flip`` est un défaut du jeu de test et l'objet est
    centré ; l'intégrer à la normalité réduirait la capacité de détection.
    """
    return A.Compose(
        [
            A.Affine(
                scale=(0.96, 1.04),
                translate_percent={"x": (-0.03, 0.03), "y": (-0.03, 0.03)},
                rotate=(-5, 5),
                border_mode=cv2.BORDER_REFLECT_101,
                p=0.7,
            ),
            A.RandomBrightnessContrast(
                brightness_limit=0.08,
                contrast_limit=0.08,
                p=0.5,
            ),
        ]
    )


def augment_training_image(image: np.ndarray, transform: A.Compose | None = None) -> np.ndarray:
    """Augmente une image saine normalisée et conserve ``float32`` dans ``[0, 1]``."""
    pipeline = transform or build_train_augmentation()
    augmented = pipeline(image=image)["image"].astype(np.float32)
    return np.clip(augmented, 0.0, 1.0)


def build_visualization_augmentations() -> list[tuple[str, A.BasicTransform]]:
    """Retourne des transformations déterministes et visibles pour le notebook."""
    return [
        ("Rotation +8°", A.Rotate(limit=(8, 8), border_mode=cv2.BORDER_REFLECT_101, p=1)),
        (
            "Décalage + zoom",
            A.Affine(
                scale=0.94,
                translate_percent={"x": 0.05, "y": -0.03},
                border_mode=cv2.BORDER_REFLECT_101,
                p=1,
            ),
        ),
        (
            "Luminosité + contraste",
            A.RandomBrightnessContrast(
                brightness_limit=(0.12, 0.12),
                contrast_limit=(0.12, 0.12),
                p=1,
            ),
        ),
    ]
