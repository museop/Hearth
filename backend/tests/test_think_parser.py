from app.llm.client import ThinkStreamParser


def test_think_parser_split_across_chunks() -> None:
    parser = ThinkStreamParser()
    chunks = ["<th", "ink>step 1 ", "step 2</t", "hink>Final ", "answer!"]
    thinking = []
    content = []
    for c in chunks:
        for kind, text in parser.feed(c):
            if kind == "thinking":
                thinking.append(text)
            else:
                content.append(text)
    for kind, text in parser.flush():
        if kind == "thinking":
            thinking.append(text)
        else:
            content.append(text)

    assert "".join(thinking) == "step 1 step 2"
    assert "".join(content) == "Final answer!"


def test_think_parser_plain_text() -> None:
    parser = ThinkStreamParser()
    out = parser.feed("Hello <world> no think tag") + parser.flush()
    assert all(k == "content" for k, _ in out)
    assert "".join(t for _, t in out) == "Hello <world> no think tag"
