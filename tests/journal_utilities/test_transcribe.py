"""Extended test suite for transcription service in journal_utilities."""

from unittest.mock import AsyncMock, patch

import pytest

from journal_utilities.transcribe.transcribe import TranscriptionService

BACKEND = "journal_utilities.transcribe.speaker_backend.SpeakerTranscriptionBackend"


@pytest.fixture
def transcription_service() -> TranscriptionService:
    """Set up a TranscriptionService instance with mocked models for testing."""
    with patch(BACKEND):
        return TranscriptionService(
            hf_token="test_token", device="cpu", batch_size=1, compute_type="int8"
        )


class TestOutputText:
    """Tests for the output_text method."""

    def test_output_text_single_speaker(self, transcription_service: TranscriptionService) -> None:
        """Test output_text with a single speaker."""
        input_data = [
            {
                "start": 7.622,
                "end": 23.423,
                "text": " Hello everyone and welcome.",
                "speaker": "SPEAKER_00",
            }
        ]
        expected_output = "SPEAKER_00:\nHello everyone and welcome."
        output_result = transcription_service.output_text(input_data)
        assert output_result == expected_output

    def test_output_text_multiple_speakers(
        self, transcription_service: TranscriptionService
    ) -> None:
        """Test output_text with multiple speakers."""
        input_data = [
            {"text": " Hello everyone.", "speaker": "SPEAKER_00"},
            {"text": " Welcome to the Lab.", "speaker": "SPEAKER_00"},
            {"text": " Thanks for having me.", "speaker": "SPEAKER_01"},
        ]
        output_result = transcription_service.output_text(input_data)
        assert "SPEAKER_00:" in output_result
        assert "SPEAKER_01:" in output_result
        assert "Hello everyone." in output_result
        assert "Thanks for having me." in output_result

    def test_output_text_empty_input(self, transcription_service: TranscriptionService) -> None:
        """Test output_text with empty input."""
        assert transcription_service.output_text([]) == ""

    def test_output_text_unknown_speaker(self, transcription_service: TranscriptionService) -> None:
        """Test output_text when speaker is missing."""
        input_data = [
            {"text": " Hello everyone.", "start": 0.0, "end": 1.0},
        ]
        output_result = transcription_service.output_text(input_data)
        assert "UNKNOWN:" in output_result

    def test_output_text_empty_segments(self, transcription_service: TranscriptionService) -> None:
        """Test output_text with empty text segments."""
        input_data = [
            {"text": "", "speaker": "SPEAKER_00"},
            {"text": "   ", "speaker": "SPEAKER_00"},
        ]
        output_result = transcription_service.output_text(input_data)
        assert output_result == ""

    def test_output_text_mixed_empty_and_content(
        self, transcription_service: TranscriptionService
    ) -> None:
        """Test output_text with mix of empty and content segments."""
        input_data = [
            {"text": " Hello.", "speaker": "SPEAKER_00"},
            {"text": "", "speaker": "SPEAKER_00"},
            {"text": " Goodbye.", "speaker": "SPEAKER_01"},
        ]
        output_result = transcription_service.output_text(input_data)
        assert "Hello." in output_result
        assert "Goodbye." in output_result


class TestRemoveWords:
    """Tests for the remove_words method."""

    def test_remove_words_from_dict(self, transcription_service: TranscriptionService) -> None:
        """Test removing 'words' key from a dictionary."""
        input_data = {
            "text": "Hello",
            "words": [{"word": "Hello", "start": 0.0, "end": 0.5}],
            "speaker": "SPEAKER_00",
        }
        result = transcription_service.remove_words(input_data)
        assert "words" not in result
        assert result["text"] == "Hello"
        assert result["speaker"] == "SPEAKER_00"

    def test_remove_words_from_list(self, transcription_service: TranscriptionService) -> None:
        """Test removing 'words' from list of dicts."""
        input_data = [
            {"text": "Hello", "words": [{"word": "Hello"}]},
            {"text": "World", "words": [{"word": "World"}]},
        ]
        result = transcription_service.remove_words(input_data)
        assert len(result) == 2
        assert "words" not in result[0]
        assert "words" not in result[1]

    def test_remove_words_nested(self, transcription_service: TranscriptionService) -> None:
        """Test removing 'words' from nested structures."""
        input_data = {
            "segments": [{"text": "Hello", "words": [{"word": "Hello"}]}],
            "words": ["should", "be", "removed"],
        }
        result = transcription_service.remove_words(input_data)
        assert "words" not in result
        assert "words" not in result["segments"][0]

    def test_remove_words_empty_input(self, transcription_service: TranscriptionService) -> None:
        """Test remove_words with empty inputs."""
        assert transcription_service.remove_words({}) == {}
        assert transcription_service.remove_words([]) == []

    def test_remove_words_no_words_key(self, transcription_service: TranscriptionService) -> None:
        """Test remove_words when no 'words' key exists."""
        input_data = {"text": "Hello", "speaker": "SPEAKER_00"}
        result = transcription_service.remove_words(input_data)
        assert result == input_data


class TestSimplifyTranscript:
    """Tests for the simplify_transcript method."""

    def test_simplify_transcript_basic(self, transcription_service: TranscriptionService) -> None:
        """Test simplify_transcript removes words arrays."""
        detailed = {"segments": [{"text": "Hello", "words": [{"word": "Hello", "start": 0.0}]}]}
        result = transcription_service.simplify_transcript(detailed)
        assert "words" not in result.get("segments", [{}])[0]

    def test_simplify_transcript_preserves_other_fields(
        self, transcription_service: TranscriptionService
    ) -> None:
        """Test simplify_transcript keeps non-words fields."""
        detailed = [
            {
                "text": "Hello",
                "start": 0.0,
                "end": 1.0,
                "speaker": "SPEAKER_00",
                "words": [{"word": "Hello"}],
            }
        ]
        result = transcription_service.simplify_transcript(detailed)
        assert result[0]["text"] == "Hello"
        assert result[0]["start"] == 0.0
        assert result[0]["end"] == 1.0
        assert result[0]["speaker"] == "SPEAKER_00"
        assert "words" not in result[0]


class TestTranscriptionServiceInit:
    """Tests for TranscriptionService initialization."""

    def test_initialization_stores_parameters(self) -> None:
        """Test that initialization stores all parameters."""
        with patch(BACKEND) as backend:
            service = TranscriptionService(
                hf_token="my_token", device="cuda", batch_size=16, compute_type="float16"
            )

        assert service.hf_token == "my_token"
        assert service.device == "cuda"
        assert service.batch_size == 16
        assert service.compute_type == "float16"
        backend.assert_called_once_with("my_token", "cuda", "float16", None)

    def test_passes_local_diarization_model(self, tmp_path) -> None:
        with patch(BACKEND) as backend:
            TranscriptionService(None, "cpu", 1, "int8", diarization_model=tmp_path)

        backend.assert_called_once_with(None, "cpu", "int8", tmp_path)


def test_transcribe_writes_raw_and_simplified_results(tmp_path):
    import json

    with patch(BACKEND) as backend:
        service = TranscriptionService(None, "cpu", 4, "int8")
        segments = [
            {
                "text": "Hello, Journal.",
                "start": 0.5,
                "end": 1.0,
                "speaker": "SPEAKER_00",
                "words": [
                    {"word": "Hello,", "start": 0.5, "end": 0.7, "speaker": "SPEAKER_00"},
                    {"word": "Journal.", "start": 0.7, "end": 1.0, "speaker": "SPEAKER_00"},
                ],
            }
        ]
        backend.return_value.transcribe.return_value = segments
        service.transcribe(str(tmp_path), "sample.wav")
        backend.return_value.transcribe.assert_called_once_with("sample.wav", 4)

    assert json.loads((tmp_path / "sample.json").read_text()) == segments
    assert "words" not in json.loads((tmp_path / "sample.simple.json").read_text())[0]
    assert (tmp_path / "sample.simple.txt").read_text() == "SPEAKER_00:\nHello, Journal."


def test_speaker_assignment_uses_combined_overlap():
    from journal_utilities.transcribe.speaker_backend import _add_speaker

    item = {"start": 1.0, "end": 5.0}
    _add_speaker(item, [(0.0, 2.0, "A"), (2.0, 3.5, "B"), (3.5, 6.0, "A")])
    assert item["speaker"] == "A"

    unaligned = {"word": "123!"}
    _add_speaker(unaligned, [(0.0, 2.0, "A")])
    assert unaligned == {"word": "123!"}


async def test_database_records_new_backend_provenance(tmp_path):
    from journal_utilities.transcribe.transcribe import transcribe_and_update

    db = AsyncMock()
    db.query.return_value = [{"id": "session:1", "transcribed": True}]
    with patch(BACKEND) as backend:
        backend.return_value.transcribe.return_value = []
        service = TranscriptionService(None, "cpu", 1, "int8")
        await transcribe_and_update(
            service, db, {"id": "session:1", "filename": "sample.wav"}, tmp_path, tmp_path
        )
    statement = db.query.await_args.args[0]
    assert "transcript_method: 'Faster Whisper + wav2vec2 + pyannote Community-1'" in statement


def test_ffmpeg_failure_uses_session_recovery_exception(tmp_path):
    from subprocess import CalledProcessError

    pytest.importorskip("numpy")
    from journal_utilities.transcribe.speaker_backend import _read_audio

    with patch("journal_utilities.transcribe.speaker_backend.subprocess.run") as run:
        run.side_effect = CalledProcessError(1, ["ffmpeg"])
        with pytest.raises(RuntimeError, match="FFmpeg could not decode") as raised:
            _read_audio(tmp_path / "invalid.wav")
    assert raised.value.__cause__ is run.side_effect


def test_speaker_turns_preserve_text_word_order_and_real_intervals():
    from journal_utilities.transcribe.speaker_backend import _split_speaker_turns

    text = "  Hello, Journal.  123 Goodbye! "
    words = [
        {"word": "Hello,", "start": 0.0, "end": 0.5, "speaker": "A"},
        {"word": "Journal.", "start": 0.5, "end": 1.0, "speaker": "A"},
        {"word": "123"},
        {"word": "Goodbye!", "start": 2.0, "end": 2.5, "speaker": "B"},
    ]
    turns = _split_speaker_turns({"text": text, "words": words})
    assert [turn["speaker"] for turn in turns] == ["A", "B"]
    assert "".join(turn["text"] for turn in turns) == text
    assert [word for turn in turns for word in turn["words"]] == words
    assert [(turn["start"], turn["end"]) for turn in turns] == [(0.0, 1.0), (2.0, 2.5)]


@pytest.mark.parametrize("bounds", [{}, {"start": 0.0, "end": 2.0}])
def test_untimed_speaker_runs_keep_labels_text_and_source_bounds(bounds):
    from journal_utilities.transcribe.speaker_backend import _split_speaker_turns

    text = "  ♪  hello ! "
    words = [
        {"word": "♪", "speaker": "A"},
        {"word": "hello", "speaker": "B", "start": 0.5, "end": 1.0},
        {"word": "!", "speaker": "C"},
    ]
    turns = _split_speaker_turns({**bounds, "text": text, "words": words})
    assert [turn["speaker"] for turn in turns] == ["A", "B", "C"]
    assert "".join(turn["text"] for turn in turns) == text
    assert [word for turn in turns for word in turn["words"]] == words
    assert (turns[1]["start"], turns[1]["end"]) == (0.5, 1.0)
    for turn in (turns[0], turns[2]):
        assert {k: turn[k] for k in ("start", "end") if k in turn} == bounds
        assert "start" not in turn["words"][0] and "end" not in turn["words"][0]
