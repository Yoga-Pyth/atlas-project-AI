from atlas_project_ai.ingest.csv_loader import load_tickets


def test_load_tickets_and_skip_bad_row(tmp_path):
    path = tmp_path / "tickets.csv"
    path.write_text(
        "id,title,description,status,priority\n"
        "1,Login,Can't login,open,high\n"
        "2,,Missing title,open,low\n",
        encoding="utf-8",
    )
    records, errors = load_tickets(path)
    assert len(records) == 1
    assert records[0].id == "ticket:1"
    assert len(errors) == 1


def test_missing_required_columns(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("id,title\n1,Hello\n", encoding="utf-8")
    records, errors = load_tickets(path)
    assert records == []
    assert "description" in errors[0]
