from pathlib import Path

import pytest

from app.tools import local


@pytest.mark.asyncio
async def test_local_file_and_shell_tools(tmp_path: Path) -> None:
    ws = str(tmp_path)

    write_res = await local.write_file({"path": "notes/hello.txt", "content": "line1\nline2\nline3\n"}, ws)
    assert "Successfully wrote" in write_res

    read_res = await local.read_file({"path": "notes/hello.txt", "start_line": 2, "end_line": 3}, ws)
    assert "2: line2" in read_res
    assert "3: line3" in read_res
    assert "1: line1" not in read_res

    edit_res = await local.edit_file({"path": "notes/hello.txt", "target": "line2", "replacement": "LINE_TWO"}, ws)
    assert "Successfully replaced 1" in edit_res

    search_res = await local.search_files({"pattern": "LINE_TWO"}, ws)
    assert "hello.txt:2: LINE_TWO" in search_res

    list_res = await local.list_directory({"path": ".", "max_depth": 2}, ws)
    assert "notes/" in list_res
    assert "hello.txt" in list_res

    shell_res = await local.run_shell({"command": "echo hi-from-shell"}, ws)
    assert "Exit code: 0" in shell_res
    assert "hi-from-shell" in shell_res


@pytest.mark.asyncio
async def test_workspace_boundary_restriction(tmp_path: Path) -> None:
    from app.tools.registry import ToolRegistry

    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")

    registry = ToolRegistry()

    # Relative ../ traversal blocked when restricted
    res_rel = await registry.execute(
        "read_file",
        {"path": "../secret.txt"},
        str(ws_dir),
        restrict_to_workspace=True,
    )
    assert res_rel.startswith("Error: Access denied:")

    # Absolute path outside workspace blocked when restricted
    res_abs = await registry.execute(
        "write_file",
        {"path": str(tmp_path / "evil.txt"), "content": "x"},
        str(ws_dir),
        restrict_to_workspace=True,
    )
    assert res_abs.startswith("Error: Access denied:")
    assert not (tmp_path / "evil.txt").exists()

    # run_shell cwd outside workspace blocked when restricted
    res_cwd = await registry.execute(
        "run_shell",
        {"command": "pwd", "cwd": str(tmp_path)},
        str(ws_dir),
        restrict_to_workspace=True,
    )
    assert res_cwd.startswith("Error: Access denied:")

    # Symlink escaping workspace blocked when restricted
    escape_link = ws_dir / "link.txt"
    escape_link.symlink_to(outside)
    res_sym = await registry.execute(
        "read_file",
        {"path": "link.txt"},
        str(ws_dir),
        restrict_to_workspace=True,
    )
    assert res_sym.startswith("Error: Access denied:")

    # Same path allowed when restrict_to_workspace=False
    res_unrestricted = await registry.execute(
        "read_file",
        {"path": "../secret.txt"},
        str(ws_dir),
        restrict_to_workspace=False,
    )
    assert "top-secret" in res_unrestricted
