"""Chargement reproductible de la catégorie ``metal_nut`` de MVTec AD."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Sequence

import numpy as np
from PIL import Image


DEFAULT_IMAGE_SIZE = (128, 128)
DEFECT_TYPES = ("bent", "color", "flip", "scratch")
DATASET_REPOSITORY = "MSherbinii/mvtec-ad-metal-nut"

Split = Literal["train", "test"]


def _validate_dataset_dir(dataset_dir: Path) -> Path:
    dataset_dir = Path(dataset_dir)
    required = (dataset_dir / "train" / "good", dataset_dir / "test" / "good")
    missing = [str(path) for path in required if not path.is_dir()]
    if missing:
        raise FileNotFoundError(
            "Dataset MVTec metal_nut incomplet ou introuvable. Dossiers absents : "
            + ", ".join(missing)
        )
    return dataset_dir


def download_metal_nut(dataset_dir: Path | str = Path("metal_nut"), force: bool = False) -> Path:
    """Télécharge ``metal_nut`` depuis Hugging Face si le dataset n'est pas déjà complet."""
    destination = Path(dataset_dir)
    try:
        return _validate_dataset_dir(destination)
    except FileNotFoundError:
        if destination.exists() and not force:
            raise

    try:
        from huggingface_hub import snapshot_download
    except ModuleNotFoundError as error:
        raise ImportError(
            "huggingface-hub est requis pour télécharger le dataset. "
            "Exécutez : uv sync --group dl"
        ) from error

    snapshot_download(
        repo_id=DATASET_REPOSITORY,
        repo_type="dataset",
        local_dir=destination.parent,
        allow_patterns=["metal_nut/**"],
        force_download=force,
    )
    return _validate_dataset_dir(destination)


def get_image_paths(dataset_dir: Path | str, split: Split, category: str) -> list[Path]:
    """Retourne les images PNG triées d'une partition et catégorie MVTec."""
    if split not in {"train", "test"}:
        raise ValueError("split doit être 'train' ou 'test'.")
    if split == "train" and category != "good":
        raise ValueError("MVTec ne fournit que train/good pour metal_nut.")
    if split == "test" and category not in {"good", *DEFECT_TYPES}:
        raise ValueError(f"Catégorie inconnue : {category!r}.")

    directory = _validate_dataset_dir(Path(dataset_dir)) / split / category
    paths = sorted(directory.glob("*.png"))
    if not paths:
        raise FileNotFoundError(f"Aucune image PNG dans {directory}.")
    return paths


def get_ground_truth_paths(dataset_dir: Path | str, defect: str) -> list[Path]:
    """Retourne les masques de vérité terrain triés d'un type de défaut."""
    if defect not in DEFECT_TYPES:
        raise ValueError(f"Défaut inconnu : {defect!r}.")
    directory = _validate_dataset_dir(Path(dataset_dir)) / "ground_truth" / defect
    paths = sorted(directory.glob("*_mask.png"))
    if not paths:
        raise FileNotFoundError(f"Aucun masque PNG dans {directory}.")
    return paths


def load_image(path: Path | str, image_size: tuple[int, int] = DEFAULT_IMAGE_SIZE) -> np.ndarray:
    """Charge une image RGB, la redimensionne et la normalise dans ``[0, 1]``."""
    with Image.open(path) as image:
        resized = image.convert("RGB").resize(image_size, Image.Resampling.BILINEAR)
        return np.asarray(resized, dtype=np.float32) / 255.0


def load_images(paths: Sequence[Path | str], image_size: tuple[int, int] = DEFAULT_IMAGE_SIZE) -> np.ndarray:
    """Charge un lot d'images en ``float32`` de forme ``(N, H, W, 3)``."""
    if not paths:
        raise ValueError("La liste d'images ne peut pas être vide.")
    return np.stack([load_image(path, image_size) for path in paths]).astype(np.float32)


def load_mask(path: Path | str, image_size: tuple[int, int] = DEFAULT_IMAGE_SIZE) -> np.ndarray:
    """Charge un masque binaire MVTec redimensionné, de forme ``(H, W)``."""
    with Image.open(path) as image:
        resized = image.convert("L").resize(image_size, Image.Resampling.NEAREST)
        return (np.asarray(resized, dtype=np.uint8) > 0).astype(np.float32)


def split_train_validation(
    images: np.ndarray,
    validation_fraction: float = 0.20,
    random_seed: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """Sépare de façon reproductible des images saines train et validation."""
    if not 0 < validation_fraction < 1:
        raise ValueError("validation_fraction doit être strictement comprise entre 0 et 1.")
    if len(images) < 2:
        raise ValueError("Au moins deux images sont nécessaires au split.")

    indices = np.random.default_rng(random_seed).permutation(len(images))
    validation_count = round(len(images) * validation_fraction)
    if validation_count in {0, len(images)}:
        raise ValueError("La fraction de validation ne permet pas deux partitions non vides.")
    return images[indices[validation_count:]], images[indices[:validation_count]]
