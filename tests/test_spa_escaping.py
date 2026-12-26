"""Regression tests for SPA escaping of quoted/HTML metadata and cue timing."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node is required to execute the static SPAs")

INTERFACE_PREAMBLE = r"""
globalThis.__nodes = {};
globalThis.window = {
    location: { hash: '' },
    scrollTo() {},
    addEventListener() {},
};
globalThis.document = {
    addEventListener() {},
    getElementById(id) {
        if (!globalThis.__nodes[id]) {
            globalThis.__nodes[id] = {
                innerHTML: '',
                value: '',
                style: {},
                focus() {},
                classList: {
                    add() {},
                    remove() {},
                    toggle() {},
                    contains() { return false; },
                },
            };
        }
        return globalThis.__nodes[id];
    },
    querySelectorAll() { return []; },
};
"""

INTERFACE_HARNESS = r"""
const metadataVideo = {
    id: 'vid00000001',
    title: 'Title "quoted" <b>bold</b>',
    upload_date: '20240101"><img src=x onerror=alert(1)>',
    duration: 60,
    category: 'Category "q" <i>',
    has_transcript: true,
    has_audio: false,
    thumbnail_url: 'https://img.example/a.jpg" onerror="alert(1)',
    search_snippet: 'snippet <script>alert(1)</script>',
};
renderVideoGrid([metadataVideo], false);
const gridHtml = __nodes.videoGrid.innerHTML;

api = async (path) => {
    if (path !== '/videos/vid00000001') {
        throw new Error(`unexpected api ${path}`);
    }
    return {
        id: 'vid00000001',
        title: 'Detail "quoted" <b>',
        upload_date: '2024"><script>alert(1)</script>',
        youtube_url: 'https://youtu.be/vid00000001" onclick="alert(1)',
        category: 'Category "q" <i>',
        series: 'Series <s>',
        episode: '1',
        has_transcript: false,
        has_audio: false,
        duration: 3600,
    };
};

(async () => {
    await loadVideoDetail('vid00000001');
    const detailHtml = __nodes.videoDetailContent.innerHTML;
    api = async () => ({
        id: 'vid00000001',
        title: 'Fallback',
        upload_date: '',
        youtube_url: 'javascript:alert(1)',
        has_transcript: false,
        has_audio: false,
    });
    await loadVideoDetail('vid00000001');
    process.stdout.write(JSON.stringify({
        grid: gridHtml,
        detail: detailHtml,
        fallback: __nodes.videoDetailContent.innerHTML,
    }));
})().catch(err => { console.error(err); process.exit(1); });
"""

SITE_PREAMBLE = r"""
globalThis.window = {
    location: { hash: '#/' },
    addEventListener() {},
};
globalThis.document = {
    addEventListener() {},
    getElementById() { return null; },
    querySelectorAll() { return []; },
};
"""

SITE_HARNESS = r"""
state.currentItem = {
    title: 'Talk "quoted" <b>',
    series: 'Series',
    parts: [{ video_id: 'vid00000001', title: 'Part "one"' }],
    speakers: {},
    transcripts: [{
        video_id: 'vid00000001',
        segments: [
            {
                start: '0" onmouseover="alert(1)',
                end: '1"><img src=x onerror=alert(1)>',
                text: 'first <b>',
                speaker: 'SPEAKER_00',
            },
            { start: 1.5, end: 2.25, text: 'second', speaker: 'SPEAKER_00' },
        ],
    }],
    translations: {
        es: [{
            cues: [
                { start: '2" onclick="alert(1)', end: '<script>', text: 'hola <i>' },
            ],
        }],
    },
};
state.currentPartIndex = 0;
state.currentLanguage = 'original';
const originalCues = renderTranscriptCues();
state.currentLanguage = 'es';
const translatedCues = renderTranscriptCues();
process.stdout.write(JSON.stringify({ originalCues, translatedCues }));
"""


def _run_spa(script: Path, preamble: str, harness: str, tmp_path: Path) -> dict:
    source = script.read_text(encoding="utf-8")
    runner = tmp_path / "runner.js"
    runner.write_text(f"{preamble}\n{source}\n{harness}\n", encoding="utf-8")
    result = subprocess.run(
        [NODE, str(runner)], capture_output=True, text=True, timeout=15, check=False
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_interface_spa_escapes_quoted_html_metadata(tmp_path):
    data = _run_spa(
        ROOT / "src/journal_utilities/interface/static/app.js",
        INTERFACE_PREAMBLE,
        INTERFACE_HARNESS,
        tmp_path,
    )
    grid = data["grid"]
    assert "<img src=x" not in grid
    assert "20240101&quot;&gt;&lt;img src=x onerror=alert(1)&gt;" in grid
    assert "Title &quot;quoted&quot; &lt;b&gt;bold&lt;/b&gt;" in grid
    assert 'a.jpg" onerror' not in grid
    assert "a.jpg&quot; onerror=&quot;alert(1)" in grid

    detail = data["detail"]
    assert 'Detail "quoted"' not in detail
    assert "Detail &quot;quoted&quot; &lt;b&gt;" in detail
    assert '2024"><script>' not in detail
    assert "2024&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;" in detail
    assert 'https://youtu.be/vid00000001" onclick' not in detail
    assert 'href="https://youtu.be/vid00000001&quot; onclick=&quot;alert(1)"' in detail

    fallback = data["fallback"]
    assert "javascript:" not in fallback
    assert 'href="https://www.youtube.com/watch?v=vid00000001"' in fallback


def test_site_spa_validates_and_escapes_cue_timing(tmp_path):
    data = _run_spa(
        ROOT / "src/journal_utilities/site/static/app.js",
        SITE_PREAMBLE,
        SITE_HARNESS,
        tmp_path,
    )
    original = data["originalCues"]
    assert "onmouseover" not in original
    assert "<img" not in original
    assert 'data-start="0" data-end="0"' in original
    assert 'data-start="1.5" data-end="2.25"' in original
    assert "00:01" in original
    assert "first &lt;b&gt;" in original

    translated = data["translatedCues"]
    assert "onclick" not in translated
    assert "<script" not in translated
    assert 'data-start="0" data-end="0"' in translated
    assert "hola &lt;i&gt;" in translated
