"""Scores d'anomalie, seuils et mesures de localisation."""

from __future__ import annotations

from typing import Any

import numpy as np
from skimage.metrics import structural_similarity


def reconstruction_scores(model: Any, images: np.ndarray, batch_size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Calcule MSE image, SSIM image, reconstructions et heatmaps MSE."""
    reconstructions = model.predict(images, batch_size=batch_size, verbose=0)
    error_maps = np.mean((images - reconstructions) ** 2, axis=-1)
    mse = np.mean(error_maps, axis=(1, 2))
    ssim = np.asarray([
        structural_similarity(image, reconstruction, channel_axis=-1, data_range=1.0)
        for image, reconstruction in zip(images, reconstructions)
    ])
    return mse, ssim, reconstructions, error_maps


def calibrate_healthy_thresholds(mse: np.ndarray, ssim: np.ndarray, quantile: float = 0.95) -> tuple[float, float]:
    """Calibre les seuils MSE haut et SSIM bas sur des images saines seulement."""
    if not 0 < quantile < 1:
        raise ValueError("quantile doit être strictement compris entre 0 et 1.")
    return float(np.quantile(mse, quantile)), float(np.quantile(ssim, 1 - quantile))


def pixel_auroc(error_maps: np.ndarray, masks: np.ndarray) -> float:
    """Calcule l'AUROC pixel entre heatmaps MSE et masques binaires."""
    from sklearn.metrics import roc_auc_score

    if error_maps.shape != masks.shape:
        raise ValueError("Les heatmaps et les masques doivent avoir la même forme.")
    return float(roc_auc_score(masks.ravel(), error_maps.ravel()))
