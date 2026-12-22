"""Validate column comments in sql/1-add-column-comments.sql."""

import re
from pathlib import Path

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "1-add-column-comments.sql"
ALTER_COMMENT_RE = re.compile(
    r"^ALTER\s+TABLE\s+(\w+)\s+MODIFY\s+COLUMN\s+(\w+)\s+COMMENT\s+'((?:''|[^'])*)'\s*$",
    re.IGNORECASE,
)


def _split_sql_statements(sql: str) -> list[str]:
    """Split SQL on semicolons outside single-quoted ClickHouse string literals."""
    statements: list[str] = []
    buf: list[str] = []
    in_quote = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            buf.append(ch)
            if in_quote and i + 1 < len(sql) and sql[i + 1] == "'":
                buf.append(sql[i + 1])
                i += 2
                continue
            in_quote = not in_quote
        elif ch == ";" and not in_quote:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf.clear()
        else:
            buf.append(ch)
        i += 1
    assert not in_quote, "Unclosed single-quoted string literal in SQL file"
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _parse_column_comments(path: Path) -> dict[tuple[str, str], str]:
    """Return {(table, column): unescaped_comment} for active ALTER statements."""
    active_lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("--")
    ]
    statements = _split_sql_statements("\n".join(active_lines))
    comments: dict[tuple[str, str], str] = {}
    for stmt in statements:
        match = ALTER_COMMENT_RE.match(stmt)
        assert match is not None, f"Failed to parse column comment statement:\n{stmt}"
        table, column, raw_comment = match.groups()
        comments[(table, column)] = raw_comment.replace("''", "'")
    return comments


def test_column_comments_parse_with_balanced_clickhouse_quotes():
    comments = _parse_column_comments(SQL_FILE)

    assert len(comments) > 10
    assert ("clinical_data_derived", "attribute_value") in comments
    assert ("genomic_event_derived", "mutation_status") in comments


def test_mutation_status_comment_warns_about_case_variation():
    comment = _parse_column_comments(SQL_FILE)[("genomic_event_derived", "mutation_status")]

    assert "Germline" in comment
    assert "GERMLINE" in comment
    assert "upper(mutation_status)" in comment
    assert "mutation_status != 'UNCALLED'" in comment


def test_attribute_value_comment_warns_about_case_variation():
    comment = _parse_column_comments(SQL_FILE)[("clinical_data_derived", "attribute_value")]

    assert "casing varies across studies" in comment
    assert "upper(attribute_value)" in comment
    assert "ILIKE" in comment
    assert "toFloat64OrNull(attribute_value)" in comment


def test_existing_critical_column_comments_remain_intact():
    comments = _parse_column_comments(SQL_FILE)

    age_comment = comments[("clinical_data_derived", "attribute_name")]
    assert "AGE may be floored or capped" in age_comment
    assert "DAYS_TO_BIRTH" in age_comment

    cna_comment = comments[("genomic_event_derived", "cna_alteration")]
    assert "Shallow deletion (-1)" in cna_comment
    assert "profile_type = 'gistic'" in cna_comment
