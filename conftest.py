"""Test setup: make sure a trained model exists before `brain` is imported.

`brain` loads `effigence_model.pkl` at import time, so we train it here (once,
at collection time) if it is missing. This keeps `pytest` green on a fresh
checkout without a manual training step.
"""
import os

import train_model

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "effigence_model.pkl")

if not os.path.exists(MODEL_PATH):
    train_model.train(verbose=False)
