from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from scope_test_support import (
    SCRIPT,
    initialize_git_repository,
    initialize_git_store,
    isolated_environment,
    read_json,
    run_context,
    run_git,
)


def load_project_context_module():
    spec = importlib.util.spec_from_file_location("remote_identity_context", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def configure_git_store_runtime(repo: Path, store: Path, env: dict[str, str]) -> None:
    preview = run_context("git-store-init", "--store", str(store), repo=repo, env=env)
    approved = run_context(
        "git-store-init",
        "--store",
        str(store),
        "--yes",
        repo=repo,
        env=env,
    )
    assert approved.returncode == 0, approved.stderr


def git_repository_with_remote(path: Path, remote: str) -> Path:
    initialize_git_repository(path)
    run_git(path, "remote", "add", "origin", remote)
    return path


def manifest(store: Path) -> dict[str, object]:
    return read_json(store / "project-context-store.json")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("git@github.com:acme/service.git", "github.com/acme/service"),
        ("https://GitHub.com/acme/service.git", "github.com/acme/service"),
        ("ssh://git@github.com/acme/service", "github.com/acme/service"),
        ("https://user:token@github.com/acme/service/", "github.com/acme/service"),
        (
            "git+ssh://git@gitlab.example.org/group/sub/repo.git",
            "gitlab.example.org/group/sub/repo",
        ),
        ("/tmp/store-remote.git", None),
        ("file:///tmp/store-remote.git", None),
        ("https://github.com/", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_remote_url_partitions(raw: str | None, expected: str | None) -> None:
    module = load_project_context_module()

    assert module.normalize_remote_url(raw) == expected


def test_init_records_normalized_remote_url_in_manifest(tmp_path: Path) -> None:
    env = isolated_environment(tmp_path / "xdg")
    store = tmp_path / "store"
    repo = git_repository_with_remote(
        tmp_path / "service", "git@github.com:acme/service.git"
    )
    initialize_git_store(store)
    configure_git_store_runtime(repo, store, env)

    initialized = run_context("init", repo=repo, env=env)
    projects = manifest(store)["projects"]

    assert (
        initialized.returncode,
        [metadata["remote_url"] for metadata in projects.values()],
    ) == (0, ["github.com/acme/service"])


def test_init_binds_second_checkout_of_registered_remote(tmp_path: Path) -> None:
    env = isolated_environment(tmp_path / "xdg")
    store = tmp_path / "store"
    first = git_repository_with_remote(
        tmp_path / "service", "git@github.com:acme/service.git"
    )
    second = git_repository_with_remote(
        tmp_path / "service-copy", "https://github.com/acme/service.git"
    )
    initialize_git_store(store)
    configure_git_store_runtime(first, store, env)
    assert run_context("init", repo=first, env=env).returncode == 0
    project_id = next(iter(manifest(store)["projects"]))

    initialized = run_context("init", repo=second, env=env)
    bindings = read_json(tmp_path / "xdg/config/config.json")["git_store"]["project_bindings"]

    assert (
        initialized.returncode,
        bindings[str(second.resolve())],
        list(manifest(store)["projects"]),
    ) == (0, project_id, [project_id])


def test_attached_store_binds_fresh_checkout_by_remote_on_first_use(
    tmp_path: Path,
) -> None:
    first_env = isolated_environment(tmp_path / "first-xdg")
    second_env = isolated_environment(tmp_path / "second-xdg")
    store = tmp_path / "store"
    original = git_repository_with_remote(
        tmp_path / "original", "git@github.com:acme/service.git"
    )
    fresh = git_repository_with_remote(
        tmp_path / "fresh", "https://github.com/acme/service.git"
    )
    remote = initialize_git_store(store)
    configure_git_store_runtime(original, store, first_env)
    assert run_context("init", repo=original, env=first_env).returncode == 0
    run_context(
        "add-term",
        "--term",
        "Portable",
        "--definition",
        "Knowledge restored through the remote URL",
        repo=original,
        env=first_env,
    )
    project_id = next(iter(manifest(store)["projects"]))
    clone = tmp_path / "second-store"
    run_git(tmp_path, "clone", "--quiet", str(remote), str(clone))

    attached = run_context(
        "git-store-attach", "--store", str(clone), "--writable",
        repo=fresh, env=second_env,
    )
    read_only = run_context(
        "status", repo=fresh,
        env={**second_env, "PROJECT_CONTEXT_CURATOR_READ_ONLY": "1"},
    )
    unbound = not read_json(tmp_path / "second-xdg/config/config.json")[
        "git_store"
    ].get("project_bindings")
    search = run_context("search", "--query", "Portable", repo=fresh, env=second_env)
    config = read_json(tmp_path / "second-xdg/config/config.json")

    assert (attached.returncode, attached.stderr) == (0, "")
    assert ("Known component checkout detected" in read_only.stdout, unbound) == (
        True,
        True,
    )
    assert (
        search.returncode,
        config["git_store"]["project_bindings"][str(fresh.resolve())],
        "Portable" in search.stdout,
        (fresh / "docs/context/index.md").exists(),
        list(manifest(clone)["projects"]),
    ) == (0, project_id, True, True, [project_id])


def test_attach_refuses_to_replace_a_configured_local_runtime(tmp_path: Path) -> None:
    env = isolated_environment(tmp_path / "xdg")
    store = tmp_path / "store"
    repo = git_repository_with_remote(
        tmp_path / "service", "git@github.com:acme/service.git"
    )
    initialize_git_store(store)
    configure_git_store_runtime(repo, store, isolated_environment(tmp_path / "other-xdg"))
    assert run_context("init", "--visibility", "local", repo=repo, env=env).returncode == 0

    attached = run_context(
        "git-store-attach", "--store", str(store), "--writable", repo=repo, env=env
    )

    assert (
        attached.returncode,
        "already configured" in attached.stderr,
        "git_store" in read_json(tmp_path / "xdg/config/config.json"),
    ) == (1, True, False)


def test_migration_refuses_local_context_for_a_registered_remote(tmp_path: Path) -> None:
    first_env = isolated_environment(tmp_path / "first-xdg")
    second_env = isolated_environment(tmp_path / "second-xdg")
    store = tmp_path / "store"
    original = git_repository_with_remote(
        tmp_path / "original", "git@github.com:acme/service.git"
    )
    local = git_repository_with_remote(
        tmp_path / "local", "https://github.com/acme/service.git"
    )
    initialize_git_store(store)
    configure_git_store_runtime(original, store, first_env)
    assert run_context("init", repo=original, env=first_env).returncode == 0
    assert (
        run_context("init", "--visibility", "local", repo=local, env=second_env).returncode
        == 0
    )

    preview = run_context(
        "storage-migrate", "--target", "git-store", "--store", str(store),
        repo=local, env=second_env,
    )

    assert (
        preview.returncode,
        "already holds a project" in preview.stderr,
        len(manifest(store)["projects"]),
        (local / "docs/context/context.json").exists(),
    ) == (1, True, 1, True)


def test_git_store_bind_match_remote_attaches_fresh_checkout(tmp_path: Path) -> None:
    first_env = isolated_environment(tmp_path / "first-xdg")
    second_env = isolated_environment(tmp_path / "second-xdg")
    store = tmp_path / "store"
    original = git_repository_with_remote(
        tmp_path / "original", "git@github.com:acme/service.git"
    )
    fresh = git_repository_with_remote(
        tmp_path / "fresh", "https://github.com/acme/service.git"
    )
    initialize_git_store(store)
    configure_git_store_runtime(original, store, first_env)
    assert run_context("init", repo=original, env=first_env).returncode == 0
    run_context(
        "add-term",
        "--term",
        "Portable",
        "--definition",
        "Knowledge restored through the remote URL",
        repo=original,
        env=first_env,
    )
    project_id = next(iter(manifest(store)["projects"]))
    configure_git_store_runtime(fresh, store, second_env)

    bound = run_context("git-store-bind", "--match-remote", repo=fresh, env=second_env)
    search = run_context("search", "--query", "Portable", repo=fresh, env=second_env)
    config = read_json(tmp_path / "second-xdg/config/config.json")

    assert (
        bound.returncode,
        config["git_store"]["project_bindings"][str(fresh.resolve())],
        "Portable" in search.stdout,
        (fresh / "docs/context/index.md").exists(),
    ) == (0, project_id, True, True)


def test_git_store_bind_match_remote_without_registered_remote_fails(
    tmp_path: Path,
) -> None:
    env = isolated_environment(tmp_path / "xdg")
    store = tmp_path / "store"
    repo = git_repository_with_remote(
        tmp_path / "service", "git@github.com:acme/unknown.git"
    )
    initialize_git_store(store)
    configure_git_store_runtime(repo, store, env)

    bound = run_context("git-store-bind", "--match-remote", repo=repo, env=env)

    assert (bound.returncode, "matches 0 project contexts" in bound.stderr) == (1, True)


def test_update_backfills_missing_remote_url(tmp_path: Path) -> None:
    env = isolated_environment(tmp_path / "xdg")
    store = tmp_path / "store"
    repo = git_repository_with_remote(
        tmp_path / "service", "git@github.com:acme/service.git"
    )
    initialize_git_store(store)
    configure_git_store_runtime(repo, store, env)
    assert run_context("init", repo=repo, env=env).returncode == 0
    manifest_path = store / "project-context-store.json"
    stripped = manifest(store)
    for metadata in stripped["projects"].values():
        del metadata["remote_url"]
    manifest_path.write_text(json.dumps(stripped, indent=2) + "\n", encoding="utf-8")

    updated = run_context("update", repo=repo, env=env)
    projects = manifest(store)["projects"]

    assert (
        updated.returncode,
        [metadata.get("remote_url") for metadata in projects.values()],
    ) == (0, ["github.com/acme/service"])


def test_git_store_status_lists_remote_column(tmp_path: Path) -> None:
    env = isolated_environment(tmp_path / "xdg")
    store = tmp_path / "store"
    repo = git_repository_with_remote(
        tmp_path / "service", "git@github.com:acme/service.git"
    )
    initialize_git_store(store)
    configure_git_store_runtime(repo, store, env)
    assert run_context("init", repo=repo, env=env).returncode == 0

    status = run_context("git-store-status", repo=repo, env=env)

    assert "| service | github.com/acme/service |" in status.stdout
