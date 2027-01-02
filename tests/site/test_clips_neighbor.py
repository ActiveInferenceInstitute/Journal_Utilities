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
