"""Entraînement reproductible et suivi MLflow des auto-encodeurs."""

from __future__ import annotations

from typing import Any


def train_autoencoder(
    model: Any,
    encoder: Any,
    x_train: Any,
    x_validation: Any,
    *,
    batch_size: int,
    max_epochs: int,
    patience: int,
    experiment_name: str,
    run_name: str,
    tracking_uri: str = "sqlite:///mlflow.db",
) -> tuple[Any, str]:
    """Entraîne sur des images saines et retourne l'historique et l'identifiant MLflow."""
    import mlflow
    from tensorflow import keras

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)
    early_stopping = keras.callbacks.EarlyStopping(
        monitor="val_loss", patience=patience, restore_best_weights=True, verbose=1
    )
    input_shape = tuple(model.input_shape[1:])
    latent_shape = tuple(encoder.output_shape[1:])
    compression_ratio = int((input_shape[0] * input_shape[1] * input_shape[2]) / (latent_shape[0] * latent_shape[1] * latent_shape[2]))

    with mlflow.start_run(run_name=run_name) as active_run:
        mlflow.log_params({
            "input_shape": str(input_shape),
            "latent_shape": str(latent_shape),
            "compression_ratio": compression_ratio,
            "optimizer": "Adam",
            "loss": "MSE",
            "ssim_role": "complementary_evaluation_metric",
            "batch_size": batch_size,
            "max_epochs": max_epochs,
            "early_stopping_patience": patience,
        })
        history = model.fit(
            x_train, x_train,
            validation_data=(x_validation, x_validation),
            batch_size=batch_size, epochs=max_epochs,
            callbacks=[early_stopping], verbose=2,
        )
        for epoch, (loss, val_loss) in enumerate(zip(history.history["loss"], history.history["val_loss"])):
            mlflow.log_metrics({"train_mse": float(loss), "validation_mse": float(val_loss)}, step=epoch)
        mlflow.log_metric("best_validation_mse", float(min(history.history["val_loss"])))
        run_id = active_run.info.run_id
    return history, run_id
