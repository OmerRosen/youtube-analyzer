from youtube_transcript_api import (
    YouTubeTranscriptApi,
    TranscriptsDisabled,
    NoTranscriptFound,
    VideoUnavailable,
)
from config import MAX_TRANSCRIPT_CHARS


def get_transcript(video_id: str) -> tuple[str | None, str | None]:
    """Return (transcript_text, error_reason). error_reason is None on success."""
    try:
        segments = YouTubeTranscriptApi.get_transcript(video_id, languages=["en"])
    except TranscriptsDisabled:
        return None, "transcripts_disabled"
    except VideoUnavailable:
        return None, "video_unavailable"
    except NoTranscriptFound:
        # Try any auto-generated transcript in any language
        try:
            transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
            transcript = transcript_list.find_generated_transcript(
                transcript_list._manually_created_transcripts.keys()
                or transcript_list._generated_transcripts.keys()
            )
            segments = transcript.fetch()
        except Exception:
            try:
                transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
                for t in transcript_list:
                    segments = t.fetch()
                    break
                else:
                    return None, "no_transcript"
            except Exception as e:
                return None, f"fetch_error: {e}"
    except Exception as e:
        return None, f"fetch_error: {e}"

    text = " ".join(seg["text"] for seg in segments)
    if len(text) > MAX_TRANSCRIPT_CHARS:
        text = text[:MAX_TRANSCRIPT_CHARS] + "\n[TRANSCRIPT TRUNCATED FOR LENGTH]"
    return text, None
