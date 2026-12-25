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
