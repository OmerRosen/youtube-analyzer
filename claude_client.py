import time
import xml.etree.ElementTree as ET
import anthropic
from config import ANTHROPIC_API_KEY, CLAUDE_MODEL, MAX_RETRIES, RETRY_BACKOFF_BASE

_SYSTEM_PROMPT = """You are a YouTube content analyst. Analyze video transcripts and produce three outputs:
1. An SEO-friendly description (150-300 words) that summarizes the content with relevant keywords naturally integrated.
2. A compelling title with a hook that performs well in YouTube search and click-through.
3. A list of 8-20 timestamped highlights, each capturing a key moment, insight, or topic shift.

The timestamps in the highlights should correspond to actual positions in the transcript based on content flow. Estimate timestamps reasonably from the transcript structure.

Respond ONLY with the following XML structure, no preamble or explanation:

<analysis>
  <title>The compelling title here</title>
  <description>The SEO description here</description>
  <highlights>
    <highlight>
      <timestamp>MM:SS</timestamp>
      <text>Brief description of the highlight</text>
    </highlight>
  </highlights>
</analysis>"""


class ClaudeAnalysisError(Exception):
    pass


def analyze_transcript(
    video_title: str,
    transcript: str,
    video_id: str,
    published_at: str,
) -> dict:
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    user_message = (
        f"Video title: {video_title}\n"
        f"Published: {published_at}\n"
        f"Video ID: {video_id}\n\n"
        f"Transcript:\n{transcript}\n\n"
        "Analyze this transcript and produce the three outputs as specified."
    )

    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            response = client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=4096,
                system=[
                    {
                        "type": "text",
                        "text": _SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": user_message}],
            )
            raw = response.content[0].text
            return _parse_response(raw, video_id)

        except anthropic.RateLimitError as e:
            last_error = e
            wait = 60 * (2 ** attempt)
            print(f"  Rate limit hit, waiting {wait}s before retry {attempt + 1}/{MAX_RETRIES}...", flush=True)
            time.sleep(wait)
        except anthropic.APIStatusError as e:
            if e.status_code >= 500:
                last_error = e
                wait = RETRY_BACKOFF_BASE ** attempt
                time.sleep(wait)
            else:
                raise ClaudeAnalysisError(f"Claude API error: {e}") from e
        except ClaudeAnalysisError:
            raise
        except Exception as e:
            raise ClaudeAnalysisError(f"Unexpected error calling Claude: {e}") from e

    raise ClaudeAnalysisError(f"Claude API failed after {MAX_RETRIES} retries: {last_error}")


def _parse_response(raw: str, video_id: str) -> dict:
    import re

    match = re.search(r"<analysis>(.*?)</analysis>", raw, re.DOTALL)
    if not match:
        _save_error_response(video_id, raw)
        raise ClaudeAnalysisError(
            f"Could not find <analysis> block in Claude response for {video_id}. "
            f"Raw response saved to {video_id}_error.txt"
        )

    try:
        root = ET.fromstring(f"<analysis>{match.group(1)}</analysis>")
    except ET.ParseError as e:
        _save_error_response(video_id, raw)
        raise ClaudeAnalysisError(f"XML parse error for {video_id}: {e}") from e

    title = root.findtext("title", "").strip()
    description = root.findtext("description", "").strip()

    highlights = []
    for h in root.findall(".//highlight"):
        ts = (h.findtext("timestamp") or "").strip()
        text = (h.findtext("text") or "").strip()
        if ts and text:
            highlights.append({"timestamp": ts, "text": text})

    if not title or not description or not highlights:
        _save_error_response(video_id, raw)
        raise ClaudeAnalysisError(
            f"Incomplete response for {video_id}: missing title, description, or highlights."
        )

    return {"title": title, "description": description, "highlights": highlights}


def _save_error_response(video_id: str, raw: str) -> None:
    try:
        with open(f"{video_id}_error.txt", "w", encoding="utf-8") as f:
            f.write(raw)
    except Exception:
        pass
