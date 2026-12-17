"""Unit tests for Spotify-to-YouTube-Music candidate scoring."""

from app.services.spotify_resolver import score_youtube_candidate


def test_spotify_scorer_prefers_exact_duration_and_official_topic():
    official_hit = {
        "id": "abc123",
        "title": "Blinding Lights",
        "channel": "The Weeknd - Topic",
        "duration": 200.0,
    }
    remix_hit = {
        "id": "xyz999",
        "title": "Blinding Lights (Slowed + Reverb)",
        "channel": "Random Remix Channel",
        "duration": 245.0,
    }

    s1 = score_youtube_candidate(official_hit, "Blinding Lights", ["The Weeknd"], 200.0)
    s2 = score_youtube_candidate(remix_hit, "Blinding Lights", ["The Weeknd"], 200.0)

    assert s1.confidence >= 90
    assert s1.is_official is True
    assert s2.confidence < 40
    assert s1.confidence > s2.confidence
