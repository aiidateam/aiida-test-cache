"""Unit tests for ``import_with_migrate``."""
from pathlib import Path

import pytest
from aiida.common.exceptions import IncompatibleStorageSchema

from aiida_test_cache.archive_cache import _utils


def test_import_with_migrate_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """``import_with_migrate`` delegates directly to ``import_archive`` without importing ``get_format``."""
    archive_path = tmp_path / "cache.aiida"
    calls: list[Path] = []

    def fake_import(path: Path, *_args: object, **_kwargs: object) -> None:
        calls.append(path)

    monkeypatch.setattr(_utils, "import_archive", fake_import)
    _utils.import_with_migrate(archive_path)
    assert calls == [archive_path]


def test_import_with_migrate_migrates_incompatible_archive(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """On ``IncompatibleStorageSchema``, ``import_with_migrate`` migrates via ``get_format`` and retries."""
    from aiida.tools.archive import abstract as archive_abstract

    archive_path = tmp_path / "legacy.aiida"
    events: list[tuple[str, object]] = []
    attempt = 0

    class DummyFormat:
        latest_version = "main_9999"

        def migrate(
            self,
            in_path: Path,
            out_path: Path,
            version: str,
            force: bool = False,
            compression: int = 6,
        ) -> None:
            events.append(("migrate", (in_path, out_path, version, force, compression)))

    def fake_import(_path: Path, *_args: object, **_kwargs: object) -> None:
        nonlocal attempt
        attempt += 1
        events.append(("import", attempt))
        if attempt == 1:
            raise IncompatibleStorageSchema("outdated")

    monkeypatch.setattr(_utils, "import_archive", fake_import)
    monkeypatch.setattr(archive_abstract, "get_format", DummyFormat)
    monkeypatch.setattr(_utils, "echo_warning", lambda msg: events.append(("warn", msg)))

    _utils.import_with_migrate(archive_path)

    assert events[0] == ("import", 1)
    assert events[1][0] == "warn"
    assert events[2] == ("migrate", (archive_path, archive_path, "main_9999", True, 6))
    assert events[3] == ("import", 2)


def test_import_with_migrate_forbid_migration(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When ``forbid_migration=True``, ``IncompatibleStorageSchema`` propagates without migration."""
    archive_path = tmp_path / "legacy.aiida"

    def fake_import(_path: Path, *_args: object, **_kwargs: object) -> None:
        raise IncompatibleStorageSchema("outdated")

    monkeypatch.setattr(_utils, "import_archive", fake_import)

    with pytest.raises(IncompatibleStorageSchema, match="outdated"):
        _utils.import_with_migrate(archive_path, forbid_migration=True)
