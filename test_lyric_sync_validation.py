import pytest

from lyric_sync import validate_alignment


def test_validate_alignment_allows_long_instrumental_break():
    lines = ["first verse", "second verse"]
    aligned = [
        (10_000, 15_000, lines[0], 1.0),
        (50_000, 55_000, lines[1], 1.0),
    ]

    validate_alignment(lines, aligned)


def test_validate_alignment_rejects_minute_scale_misassignment():
    lines = ["first verse", "second verse"]
    aligned = [
        (10_000, 15_000, lines[0], 1.0),
        (90_000, 95_000, lines[1], 1.0),
    ]

    with pytest.raises(RuntimeError, match="Suspicious lyric gap"):
        validate_alignment(lines, aligned)
