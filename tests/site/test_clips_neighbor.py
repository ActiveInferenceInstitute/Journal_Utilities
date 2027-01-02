"""A non-chapter list entry is not the next chapter's start."""

from journal_utilities.site.pages_site import _clips


def test_non_dict_neighbor_falls_back_to_part_duration() -> None:
    """``endOffsetTime`` is the next chapter start, else the part duration.

    Entries that are not chapter objects are skipped. They must not abort the
    clip list, and the preceding chapter uses the duration when no later chapter
    supplies a start.
    """
    clips = _clips(
        {
            "url": "https://www.youtube.com/watch?v=vid00000001",
            "duration": 100,
            "chapters": [
                {"title": "A", "start": 0},
                {"title": "B", "start": 30},
                "not a chapter",
            ],
        }
    )
    assert [clip["name"] for clip in clips] == ["A", "B"]
    assert clips[0]["endOffsetTime"] == 30
    assert clips[1]["endOffsetTime"] == 100


def test_skipped_middle_entries_do_not_create_overlapping_clips() -> None:
    part = {
        "duration": 100,
        "chapters": [
            {"title": "A", "start": 0},
            None,
            {"title": "missing start"},
            {"title": "B", "start": 30},
        ],
    }
    clips = _clips(part)
    assert [(c["startOffsetTime"], c["endOffsetTime"]) for c in clips] == [(0, 30), (30, 100)]


def test_one_usable_chapter_is_not_a_chapter_structure() -> None:
    assert _clips({"chapters": [{"start": 0}, None]}) == []
