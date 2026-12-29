"""Tests for scripts/translate_subtitles_openrouter.py (pure logic, no network)."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from translate_subtitles_openrouter import (  # noqa: E402
    translate_srt,
    translation_filename,
)

SRT = (
    "1\r\n00:00:02,940 --> 00:00:05,939\r\nhello there,\r\n\r\n"
    "2\r\n00:00:17,359 --> 00:00:20,520\r\ngood morning\r\n"
)


def test_translation_filename_strips_noisy_suffixes():
    assert translation_filename(Path("Reward Is Not Necessary.en(ca).srt"), "es") == (
        "Reward Is Not Necessary.en(ca).es.srt"
    )
    assert translation_filename(Path("Reward Is Not Necessary.en.srt"), "es") == (
        "Reward Is Not Necessary.es.srt"
    )
    assert translation_filename(Path("whatever.m4a.srt"), "fr") == "whatever.fr.srt"


def test_translate_srt_success_path(monkeypatch):
    from translate_subtitles_openrouter import translate_batch  # noqa: E402

    monkeypatch.setattr(
        "translate_subtitles_openrouter.translate_batch",
        lambda texts, lang, model, api_key, base_url, max_tokens=16000: texts,
    )
    out, fallbacks, cues = translate_srt(SRT, "es", "m", "k", "http://x", 60, 2)
    assert fallbacks == 0 and cues == 2
    assert out.replace("\r\n", "\n") == (
        "1\n00:00:02,940 --> 00:00:05,939\nhello there,\n\n"
        "2\n00:00:17,359 --> 00:00:20,520\ngood morning\n"
    )
    assert translate_batch  # keep the import referenced / avoid unused warning


def test_translate_srt_falls_back_to_source_when_api_fails(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("api down")

    monkeypatch.setattr("translate_subtitles_openrouter.translate_batch", boom)
    out, fallbacks, cues = translate_srt(SRT, "es", "m", "k", "http://x", 60, 2)
    # Both single-cue chunks fell back to the source text; structure preserved.
    assert fallbacks == 2 and cues == 2
    assert out.replace("\r\n", "\n") == (
        "1\n00:00:02,940 --> 00:00:05,939\nhello there,\n\n"
        "2\n00:00:17,359 --> 00:00:20,520\ngood morning\n"
    )


def test_translate_srt_preserves_numeric_only_cue_text(monkeypatch):
    srt = (
        "1\r\n00:00:02,940 --> 00:00:05,939\r\n1984\r\n\r\n"
        "2\r\n00:00:17,359 --> 00:00:20,520\r\ngood morning\r\n"
    )
    monkeypatch.setattr(
        "translate_subtitles_openrouter.translate_batch",
        lambda texts, lang, model, api_key, base_url, max_tokens=16000: texts,
    )
    out, fallbacks, cues = translate_srt(srt, "es", "m", "k", "http://x", 60, 2)
    assert fallbacks == 0 and cues == 2
    assert "1984" in out


def test_main_returns_nonzero_when_a_file_translation_fails(tmp_path, monkeypatch, capsys):
    from translate_subtitles_openrouter import main

    journal = tmp_path / "journal"
    item = journal / "data/video/activeinferenceinstitute/Series/Item_001"
    (item / "captions").mkdir(parents=True)
    (item / "captions" / "V.en.srt").write_text(SRT, encoding="utf-8")

    monkeypatch.setattr("sys.argv", ["prog", "--journal", str(journal), "--lang", "es"])
    monkeypatch.setattr("translate_subtitles_openrouter.load_api_key", lambda: "k")

    def boom(*args, **kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr("translate_subtitles_openrouter.translate_srt", boom)

    assert main() == 1
    assert "failed file" in capsys.readouterr().out


def test_load_api_key_requires_env_or_repo_env(monkeypatch, tmp_path):
    from translate_subtitles_openrouter import load_api_key  # noqa: E402

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr("translate_subtitles_openrouter.Path", lambda *a: tmp_path / "nope")
    try:
        load_api_key()
        raise AssertionError("should have exited")
    except SystemExit as e:
        assert "OPENROUTER_API_KEY" in str(e)


def test_existing_translation_checks_both_spellings(tmp_path):
    from translate_subtitles_openrouter import existing_translation

    item = tmp_path / "Item_001"
    legacy = item / "Translations"
    legacy.mkdir(parents=True)
    (legacy / "V.es.srt").write_text("existing", encoding="utf-8")

    found = existing_translation(item, "V.es.srt")
    assert found is not None and found.exists() and found.name == "V.es.srt"
    assert existing_translation(item, "V.de.srt") is None
    (legacy / "V.de.srt").touch()
    assert existing_translation(item, "V.de.srt") is None


def test_main_skips_existing_translation_in_legacy_spelling(tmp_path, monkeypatch, capsys):
    from translate_subtitles_openrouter import main

    journal = tmp_path / "journal"
    item = journal / "data/video/activeinferenceinstitute/Series/Item_001"
    (item / "captions").mkdir(parents=True)
    (item / "captions" / "V.en.srt").write_text(SRT, encoding="utf-8")
    (item / "Translations").mkdir()
    (item / "Translations" / "V.es.srt").write_text("existing", encoding="utf-8")

    monkeypatch.setattr("sys.argv", ["prog", "--journal", str(journal), "--lang", "es"])
    monkeypatch.setattr("translate_subtitles_openrouter.load_api_key", lambda: "k")

    def boom(*args, **kwargs):
        raise AssertionError("translate_srt must not run for already-existing output")

    monkeypatch.setattr("translate_subtitles_openrouter.translate_srt", boom)

    assert main() == 0
    out = capsys.readouterr().out
    assert "skipped 1 existing" in out
    # Nothing new was written and the legacy file is untouched.
    assert len(list(item.rglob("*.srt"))) == 2
    assert (item / "Translations" / "V.es.srt").read_text(encoding="utf-8") == "existing"


@pytest.mark.parametrize("partial", [False, True])
def test_untranslated_cues_prevent_publication_and_are_retried(
    tmp_path, monkeypatch, capsys, partial
):
    import translate_subtitles_openrouter as translator

    item = tmp_path / "data/video/activeinferenceinstitute/Series/Item_001"
    (item / "captions").mkdir(parents=True)
    source = item / "captions/V.en.srt"
    source.write_bytes(SRT.encode())
    dest = item / "translations/V.es.srt"
    argv = ["prog", "--journal", str(tmp_path), "--lang", "es"]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(translator, "load_api_key", lambda: "test")

    def unavailable(texts, *args):
        if partial and texts == ["hello there,"]:
            return ["hola,"]
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(translator, "translate_batch", unavailable)
    assert translator.main() == 1
    assert not dest.exists()
    summary = capsys.readouterr().out
    assert f"{1 if partial else 2} fallback cue(s), 1 failed file(s)" in summary

    monkeypatch.setattr(translator, "translate_batch", lambda *a: ["hola,", "buenos días"])
    assert translator.main() == 0
    expected = SRT.replace("hello there,", "hola,").replace("good morning", "buenos días")
    assert dest.read_bytes() == expected.encode()

    monkeypatch.setattr(translator, "translate_batch", unavailable)
    assert translator.main() == 0  # Completed files are resumable.
    monkeypatch.setattr(sys, "argv", [*argv, "--force"])
    assert translator.main() == 1
    assert dest.read_bytes() == expected.encode()
    assert source.read_bytes() == SRT.encode()


@pytest.mark.parametrize("content", ["[null]", '["  "]', "[[]]"])
def test_missing_provider_cue_is_not_a_success(monkeypatch, content):
    import translate_subtitles_openrouter as translator

    monkeypatch.setattr(translator, "MAX_RETRIES", 1)
    monkeypatch.setattr(translator.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        translator, "_post_chat", lambda *a: {"choices": [{"message": {"content": content}}]}
    )
    with pytest.raises(RuntimeError, match="missing translated cue"):
        translator.translate_batch(["hello"], "es", "model", "test", "https://test.invalid")


@pytest.mark.parametrize("ambiguous", [[["Primera línea", "Segunda línea"]], ["una\n\ndos"]])
def test_ambiguous_multiline_result_is_not_published_or_skipped(
    tmp_path, monkeypatch, capsys, ambiguous
):
    import translate_subtitles_openrouter as translator

    item = tmp_path / "data/video/activeinferenceinstitute/Series/Item_001"
    (item / "captions").mkdir(parents=True)
    source = item / "captions/V.en.srt"
    timing = "1\r\n00:00:01,000 --> 00:00:03,000\r\n"
    source.write_bytes((timing + "First line\r\nSecond line\r\n").encode())
    dest = item / "translations/V.es.srt"
    argv = ["prog", "--journal", str(tmp_path), "--lang", "es"]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(translator, "load_api_key", lambda: "test")
    monkeypatch.setattr(translator, "MAX_RETRIES", 1)
    monkeypatch.setattr(translator.time, "sleep", lambda seconds: None)
    replies = iter([ambiguous, [["Primera línea\r\nSegunda línea"]], ambiguous])

    def reply(base_url, api_key, body):
        assert json.loads(json.loads(body)["messages"][1]["content"]) == ["First line\nSecond line"]
        return {"choices": [{"message": {"content": json.dumps(next(replies))}}]}

    monkeypatch.setattr(translator, "_post_chat", reply)
    assert translator.main() == 1
    assert not dest.exists()
    assert "1 fallback cue(s), 1 failed file(s)" in capsys.readouterr().out
    assert translator.main() == 0
    expected = (timing + "Primera línea\r\nSegunda línea\r\n").encode()
    assert dest.read_bytes() == expected
    monkeypatch.setattr(sys, "argv", [*argv, "--force"])
    assert translator.main() == 1
    assert dest.read_bytes() == expected


@pytest.mark.parametrize("batch", [8, 4])
def test_echoed_retries_do_not_publish_even_with_zero_fallbacks(
    tmp_path, monkeypatch, capsys, batch
):
    import translate_subtitles_openrouter as translator

    item = tmp_path / "data/video/activeinferenceinstitute/Series/Item_001"
    (item / "captions").mkdir(parents=True)
    srt = "\r\n".join(
        f"{i + 1}\r\n00:00:0{i},000 --> 00:00:0{i + 1},000\r\nWelcome to part {i}.\r\n"
        for i in range(8)
    )
    (item / "captions/V.en.srt").write_bytes(srt.encode())
    dest = item / "translations/V.es.srt"
    calls = []

    def reply(base_url, api_key, body):
        texts = json.loads(json.loads(body)["messages"][1]["content"])
        calls.append(len(texts))
        return {"choices": [{"message": {"content": json.dumps(texts)}}]}

    monkeypatch.setattr(translator, "_post_chat", reply)
    monkeypatch.setattr(translator, "MAX_RETRIES", 1)
    monkeypatch.setattr(translator.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(translator, "load_api_key", lambda: "test")
    argv = ["prog", "--journal", str(tmp_path), "--lang", "es", "--batch", str(batch)]
    monkeypatch.setattr(sys, "argv", argv)
    assert translator.main() == 1
    assert calls == ([8, 4, 4] if batch == 8 else [4, 4])
    assert "English echo" in capsys.readouterr().out
    assert not dest.exists()

    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(b"previous translation")
    monkeypatch.setattr(sys, "argv", [*argv, "--force"])
    assert translator.main() == 1
    assert dest.read_bytes() == b"previous translation"


def test_retried_echo_cannot_be_hidden_by_another_translated_batch(monkeypatch):
    import translate_subtitles_openrouter as translator

    srt = "\n".join(
        f"{i + 1}\n00:00:{i:02d},000 --> 00:00:{i + 1:02d},000\nEnglish line {i}\n"
        for i in range(16)
    )

    def reply(base_url, api_key, body):
        texts = json.loads(json.loads(body)["messages"][1]["content"])
        if int(texts[0].split()[-1]) >= 8:
            texts = [text.replace("English line", "Línea") for text in texts]
        return {"choices": [{"message": {"content": json.dumps(texts)}}]}

    monkeypatch.setattr(translator, "_post_chat", reply)
    monkeypatch.setattr(translator, "MAX_RETRIES", 1)
    monkeypatch.setattr(translator.time, "sleep", lambda seconds: None)
    with pytest.raises(ValueError, match="English echo"):
        translator.translate_srt(srt, "es", "m", "test", "https://test.invalid", 8, 2)


def test_retries_can_recover_and_preserve_fixed_terms(monkeypatch):
    import translate_subtitles_openrouter as translator

    dialogue = ["Welcome!", "Thanks!", "1984", "YouTube", "GitHub", "OK", "pymdp", "2024"]
    srt = "\n".join(
        f"{i + 1}\n00:00:0{i},000 --> 00:00:0{i + 1},000\n{text}\n"
        for i, text in enumerate(dialogue)
    )

    def reply(base_url, api_key, body):
        texts = json.loads(json.loads(body)["messages"][1]["content"])
        if len(texts) < 8:
            translations = {"Welcome!": "¡Bienvenidos!", "Thanks!": "¡Gracias!"}
            texts = [translations.get(text, text) for text in texts]
        return {"choices": [{"message": {"content": json.dumps(texts)}}]}

    monkeypatch.setattr(translator, "_post_chat", reply)
    monkeypatch.setattr(translator, "MAX_RETRIES", 1)
    monkeypatch.setattr(translator.time, "sleep", lambda seconds: None)
    result, failures, cues = translator.translate_srt(
        srt, "es", "m", "test", "https://test.invalid", 8, 1
    )
    assert (failures, cues) == (0, 8)
    assert result.replace("\r\n", "\n") == srt.replace("Welcome!", "¡Bienvenidos!").replace(
        "Thanks!", "¡Gracias!"
    )
