"""Construction et description d'auto-encodeurs convolutionnels."""

from __future__ import annotations

from typing import Any


def build_autoencoder(
    input_shape: tuple[int, int, int],
    encoder_filters: tuple[int, int, int] = (16, 32, 16),
    learning_rate: float = 1e-3,
) -> tuple[Any, Any]:
    """Construit un auto-encodeur 3 convolutions / 3 déconvolutions.

    La perte optimisée est la MSE. Le SSIM est évalué séparément car c'est une
    mesure de similarité structurelle, utile comme score complémentaire.
    """
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers

    first, second, latent_filters = encoder_filters
    inputs = keras.Input(shape=input_shape, name="image")
    x = layers.Conv2D(first, 3, strides=2, padding="same", activation="relu", name="encoder_conv_1")(inputs)
    x = layers.Conv2D(second, 3, strides=2, padding="same", activation="relu", name="encoder_conv_2")(x)
    latent = layers.Conv2D(latent_filters, 3, strides=2, padding="same", activation="relu", name="latent")(x)
    x = layers.Conv2DTranspose(second, 3, strides=2, padding="same", activation="relu", name="decoder_deconv_1")(latent)
    x = layers.Conv2DTranspose(first, 3, strides=2, padding="same", activation="relu", name="decoder_deconv_2")(x)
    outputs = layers.Conv2DTranspose(3, 3, strides=2, padding="same", activation="sigmoid", name="reconstruction")(x)

    model = keras.Model(inputs, outputs, name="metal_nut_autoencoder")
    encoder = keras.Model(inputs, latent, name="encoder")
    model.compile(optimizer=keras.optimizers.Adam(learning_rate=learning_rate), loss="mse")
    return model, encoder


def model_description(model: Any, encoder: Any) -> dict[str, int | tuple[int, ...]]:
    """Retourne les éléments nécessaires pour commenter ``model.summary()``."""
    input_shape = tuple(int(value) for value in model.input_shape[1:])
    latent_shape = tuple(int(value) for value in encoder.output_shape[1:])
    input_values = int(input_shape[0] * input_shape[1] * input_shape[2])
    latent_values = int(latent_shape[0] * latent_shape[1] * latent_shape[2])
    if input_values % latent_values:
        raise ValueError("Le ratio de compression doit être entier pour ce résumé pédagogique.")
    return {
        "input_shape": input_shape,
        "latent_shape": latent_shape,
        "input_values": input_values,
        "latent_values": latent_values,
        "compression_ratio": input_values // latent_values,
        "parameters": int(model.count_params()),
    }
