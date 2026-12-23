"""Shared test setup: provide a valid SECRET_KEY before any test module imports the app."""

import os

os.environ.setdefault("SECRET_KEY", "pytest-secret-key")
