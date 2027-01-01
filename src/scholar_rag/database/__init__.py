"""Isolated SQLite and PostgreSQL storage with a shared transactional API."""

from .connection import Database, connect

__all__ = ["Database", "connect"]
