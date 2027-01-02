"""LSTM model training on synthetic or recorded feature sequences."""

from __future__ import annotations

import logging
import time
from pathlib import Path

import numpy as np

from backend.inference.mock_data import generate_training_data
from backend.inference.feature_fusion import FUSED_FEATURE_SIZE

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).parent / "models"


def validate_training_arrays(
    X,
    y,
    *,
    num_classes: int,
    input_size: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Validate sequence arrays and return float32/int64 copies."""
    if num_classes < 2 or num_classes > 100:
        raise ValueError("num_classes must be between 2 and 100")
    array_x = np.asarray(X, dtype=np.float32)
    if array_x.ndim != 3:
        raise ValueError("X must have shape (samples, timesteps, features)")
    if array_x.shape[0] < 2:
        raise ValueError("At least two samples are required")
    if array_x.shape[1] < 1:
        raise ValueError("Sequences must contain at least one timestep")
    if array_x.shape[2] != input_size:
        raise ValueError(
            f"Feature size mismatch: expected {input_size}, "
            f"got {array_x.shape[2]}"
        )
    if not np.isfinite(array_x).all():
        raise ValueError("X contains NaN or infinite values")

    array_y = np.asarray(y)
    if array_y.ndim != 1:
        array_y = array_y.reshape(-1)
    if len(array_y) != array_x.shape[0]:
        raise ValueError("y length must match the number of samples")
    if not np.issubdtype(array_y.dtype, np.integer):
        raise ValueError("y must contain integer class indices")
    if array_y.min() < 0 or array_y.max() >= num_classes:
        raise ValueError(
            f"y labels must be in [0, {num_classes - 1}]"
        )
    if len(set(array_y.tolist())) < 2:
        raise ValueError("At least two classes must be present")
    return array_x, array_y.astype(np.int64)


class LstmTrainer:
    """Trains an LSTM step classifier on synthetic or recorded data."""

    def __init__(
        self,
        num_classes: int = 5,
        input_size: int = FUSED_FEATURE_SIZE,
        hidden_size: int = 128,
        num_layers: int = 2,
        learning_rate: float = 1e-3,
        epochs: int = 30,
        batch_size: int = 32,
        device: str = "cpu",
        class_names: list[str] | None = None,
    ):
        self.num_classes = num_classes
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.lr = learning_rate
        self.epochs = epochs
        self.batch_size = batch_size
        self.device = device
        self.class_names = class_names or [
            f"step_{index}"
            for index in range(num_classes)
        ]

        self.model = None
        self.training_history: list[dict] = []
        self.last_evaluation: dict | None = None
        self._is_training = False

    @property
    def is_training(self) -> bool:
        return self._is_training

    def train(self, progress_callback=None) -> dict:
        """Train the model on synthetic data.

        Args:
            progress_callback: Optional callback(epoch, total_epochs, loss, accuracy)

        Returns:
            Training summary dict.
        """
        logger.info(
            "Generating synthetic data: %s classes, 100 samples each",
            self.num_classes,
        )
        X, y, _lengths = generate_training_data(
            num_classes=self.num_classes,
            samples_per_class=100,
        )
        return self._train_arrays(
            X,
            y,
            source="synthetic",
            validation_split=0.0,
            progress_callback=progress_callback,
        )

    def train_from_arrays(
        self,
        X,
        y,
        *,
        validation_split: float = 0.2,
        class_names: list[str] | None = None,
        seed: int = 42,
        progress_callback=None,
    ) -> dict:
        """Train on recorded feature sequences with a held-out evaluation."""
        try:
            if not 0.0 <= float(validation_split) < 1.0:
                raise ValueError("validation_split must be in [0, 1)")
            if class_names:
                if len(class_names) != self.num_classes:
                    raise ValueError(
                        "class_names length must match num_classes"
                    )
                self.class_names = list(class_names)
            elif len(self.class_names) != self.num_classes:
                self.class_names = [
                    f"step_{index}" for index in range(self.num_classes)
                ]
            array_x, array_y = validate_training_arrays(
                X,
                y,
                num_classes=self.num_classes,
                input_size=self.input_size,
            )
        except ValueError as exc:
            return {"status": "failed", "error": str(exc)}
        return self._train_arrays(
            array_x,
            array_y,
            source="recorded",
            validation_split=float(validation_split),
            seed=seed,
            progress_callback=progress_callback,
        )

    def _split_indices(
        self,
        y: np.ndarray,
        validation_split: float,
        seed: int,
    ) -> tuple[list[int], list[int]]:
        if validation_split <= 0.0:
            return list(range(len(y))), []
        rng = np.random.default_rng(seed)
        train_indices: list[int] = []
        val_indices: list[int] = []
        for class_id in sorted(set(y.tolist())):
            indices = np.where(y == class_id)[0]
            rng.shuffle(indices)
            if len(indices) >= 2:
                n_val = max(
                    1, min(len(indices) - 1, int(round(len(indices) * validation_split)))
                )
            else:
                n_val = 0
            val_indices.extend(indices[:n_val].tolist())
            train_indices.extend(indices[n_val:].tolist())
        return train_indices, val_indices

    def _train_arrays(
        self,
        X,
        y,
        *,
        source: str,
        validation_split: float,
        seed: int = 42,
        progress_callback=None,
    ) -> dict:
        self._is_training = True
        start_time = time.time()

        try:
            # Imported lazily so ONNX-only deployments never need torch;
            # a missing runtime still returns a structured failure.
            import torch
            import torch.nn as nn
            from torch.utils.data import DataLoader, TensorDataset

            from backend.inference.lstm_classifier import StepLSTM, save_model

            array_x = np.asarray(X, dtype=np.float32)
            array_y = np.asarray(y, dtype=np.int64)
            train_indices, val_indices = self._split_indices(
                array_y,
                validation_split,
                seed,
            )
            if not train_indices:
                raise ValueError("Training split is empty")
            logger.info(
                "Training LSTM (%s): %s train / %s validation samples",
                source,
                len(train_indices),
                len(val_indices),
            )

            train_dataset = TensorDataset(
                torch.tensor(array_x[train_indices], dtype=torch.float32),
                torch.tensor(array_y[train_indices], dtype=torch.long),
            )
            loader = DataLoader(
                train_dataset,
                batch_size=self.batch_size,
                shuffle=True,
            )

            if self.device == "auto":
                device = "cuda" if torch.cuda.is_available() else "cpu"
            elif self.device == "cuda" and not torch.cuda.is_available():
                logger.warning("CUDA requested but unavailable, using CPU")
                device = "cpu"
            else:
                device = self.device
            self.model = StepLSTM(
                input_size=self.input_size,
                hidden_size=self.hidden_size,
                num_classes=self.num_classes,
                num_layers=self.num_layers,
            ).to(device)

            optimizer = torch.optim.Adam(self.model.parameters(), lr=self.lr)
            criterion = nn.CrossEntropyLoss()

            self.training_history = []
            logger.info("Training LSTM on %s for %s epochs", device, self.epochs)
            for epoch in range(self.epochs):
                self.model.train()
                total_loss = 0.0
                correct = 0
                total = 0

                for batch_X, batch_y in loader:
                    batch_X = batch_X.to(device)
                    batch_y = batch_y.to(device)

                    optimizer.zero_grad()
                    outputs = self.model(batch_X)
                    loss = criterion(outputs, batch_y)
                    loss.backward()
                    optimizer.step()

                    total_loss += loss.item() * batch_X.size(0)
                    _, predicted = torch.max(outputs, 1)
                    correct += (predicted == batch_y).sum().item()
                    total += batch_y.size(0)

                avg_loss = total_loss / total
                accuracy = correct / total

                record = {
                    "epoch": epoch + 1,
                    "loss": round(avg_loss, 4),
                    "accuracy": round(accuracy, 4),
                }
                self.training_history.append(record)

                if progress_callback:
                    progress_callback(epoch + 1, self.epochs, avg_loss, accuracy)

                if (epoch + 1) % 10 == 0:
                    logger.info(
                        "Epoch %s/%s: loss=%.4f, acc=%.4f",
                        epoch + 1,
                        self.epochs,
                        avg_loss,
                        accuracy,
                    )

            evaluation = self._evaluate(
                array_x,
                array_y,
                val_indices,
                torch,
                nn,
            )
            self.last_evaluation = evaluation
            metadata = {
                "num_classes": self.num_classes,
                "window_sizes": [16, 32, 48],
                "class_names": self.class_names,
                "source": source,
                "trained_at": time.time(),
            }
            if evaluation["validation_accuracy"] is not None:
                metadata["validation_accuracy"] = evaluation[
                    "validation_accuracy"
                ]
                metadata["validation_samples"] = evaluation[
                    "validation_samples"
                ]

            model_path = MODEL_DIR / "lstm_step_classifier.pt"
            save_model(self.model, model_path, metadata=metadata)

            elapsed = time.time() - start_time
            summary = {
                "status": "completed",
                "source": source,
                "epochs": self.epochs,
                "final_loss": self.training_history[-1]["loss"],
                "final_accuracy": self.training_history[-1]["accuracy"],
                "validation_accuracy": evaluation["validation_accuracy"],
                "validation_loss": evaluation["validation_loss"],
                "validation_samples": evaluation["validation_samples"],
                "training_samples": len(train_indices),
                "confusion_matrix": evaluation["confusion_matrix"],
                "class_names": list(self.class_names),
                "model_path": str(model_path),
                "elapsed_seconds": round(elapsed, 1),
                "history": self.training_history,
            }
            logger.info(
                "Training completed in %.1fs, train_acc=%s val_acc=%s",
                elapsed,
                summary["final_accuracy"],
                summary["validation_accuracy"],
            )
            return summary

        except Exception as e:
            logger.error(f"Training failed: {e}")
            return {"status": "failed", "error": str(e)}
        finally:
            self._is_training = False

    def _evaluate(self, array_x, array_y, val_indices, torch, nn) -> dict:
        evaluation = {
            "validation_accuracy": None,
            "validation_loss": None,
            "validation_samples": len(val_indices),
            "confusion_matrix": None,
        }
        if not val_indices or self.model is None:
            return evaluation
        device = next(self.model.parameters()).device
        val_x = torch.tensor(
            array_x[val_indices], dtype=torch.float32
        ).to(device)
        val_y = torch.tensor(array_y[val_indices], dtype=torch.long).to(device)
        self.model.eval()
        with torch.no_grad():
            logits = self.model(val_x)
            loss = float(nn.CrossEntropyLoss()(logits, val_y).item())
            predicted = torch.argmax(logits, dim=1)
            accuracy = float((predicted == val_y).float().mean().item())
            matrix = np.zeros(
                (self.num_classes, self.num_classes), dtype=int
            )
            for truth, pred in zip(val_y.tolist(), predicted.tolist()):
                matrix[truth][pred] += 1
        evaluation.update({
            "validation_accuracy": round(accuracy, 4),
            "validation_loss": round(loss, 4),
            "confusion_matrix": matrix.tolist(),
        })
        return evaluation

    def get_status(self) -> dict:
        """Return current training status."""
        return {
            "is_training": self._is_training,
            "num_classes": self.num_classes,
            "epochs": self.epochs,
            "history": self.training_history,
            "last_evaluation": self.last_evaluation,
        }
