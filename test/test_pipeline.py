from atlas_project_ai.ingest.pipeline import IngestionPipeline


def test_pipeline_loads_local_sources(tmp_path):
    markdown = tmp_path / "markdown"
    markdown.mkdir()
    (markdown / "intro.md").write_text("# Intro\nWelcome", encoding="utf-8")
    csv_path = tmp_path / "tickets.csv"
    csv_path.write_text(
        "id,title,description\n1,Login,Cannot login\n", encoding="utf-8"
    )
    result = IngestionPipeline(markdown, csv_path).run()
    assert len(result.records) == 2
    assert result.quality.passed is True
    assert result.quality.source_counts == {"document": 1, "ticket": 1}
