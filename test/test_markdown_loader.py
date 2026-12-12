from atlas_project_ai.ingest.markdown_loader import load_markdown


def test_load_markdown(tmp_path):
    (tmp_path / "guide.md").write_text("# Guide\nUseful content", encoding="utf-8")
    records, errors = load_markdown(tmp_path)
    assert len(records) == 1
    assert records[0].title == "Guide"
    assert records[0].record_type == "document"
    assert errors == []


def test_empty_markdown_is_skipped(tmp_path):
    (tmp_path / "empty.md").write_text("  ", encoding="utf-8")
    records, errors = load_markdown(tmp_path)
    assert records == []
    assert "empty" in errors[0]
