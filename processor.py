import sys
from datetime import datetime, timezone
from transcript_client import get_transcript
from claude_client import analyze_transcript, ClaudeAnalysisError
from output_manager import is_already_processed, save_video_result, update_summary_json


def process_video(
    video: dict,
    channel_handle: str,
    anthropic_client,
    stats: dict,
    update_fn=None,
) -> None:
    video_id = video["video_id"]
    title = video["title"]
    published_at = video["published_at"]
    counter = stats.get("_counter", "?")

    prefix = f"[{counter}] {video_id}"

    if is_already_processed(channel_handle, video_id):
        print(f"{prefix}: {title[:60]} — already processed, skipping", flush=True)
        stats["already_done"] = stats.get("already_done", 0) + 1
        return

    transcript, error = get_transcript(video_id)
    if transcript is None:
        print(f"{prefix}: {title[:60]} — [SKIP] {error}", flush=True)
        stats["skipped"] = stats.get("skipped", 0) + 1
        update_summary_json(channel_handle, {
            "video_id": video_id,
            "original_title": title,
            "generated_title": None,
            "published_at": published_at,
            "output_file": None,
            "status": f"skipped_{error}",
            "processed_at": datetime.now(timezone.utc).isoformat(),
        })
        return

    print(f"{prefix}: {title[:60]} — analyzing...", end="", flush=True)
    try:
        analysis = analyze_transcript(title, transcript, video_id, published_at)
    except ClaudeAnalysisError as e:
        print(f" [ERROR] {e}", flush=True)
        stats["errors"] = stats.get("errors", 0) + 1
        return

    output_path = save_video_result(channel_handle, video_id, title, published_at, analysis)
    update_summary_json(channel_handle, {
        "video_id": video_id,
        "original_title": title,
        "generated_title": analysis["title"],
        "published_at": published_at,
        "output_file": output_path.name,
        "status": "analyzed",
        "processed_at": datetime.now(timezone.utc).isoformat(),
    })

    update_status = ""
    if update_fn is not None:
        try:
            update_fn(video_id, analysis["title"], analysis["description"])
            update_status = " [UPDATED on YouTube]"
        except Exception as e:
            update_status = f" [UPDATE FAILED: {e}]"
            print(f"\n  Warning: YouTube update failed for {video_id}: {e}", file=sys.stderr, flush=True)

    print(f" done → {output_path.name}{update_status}", flush=True)
    stats["processed"] = stats.get("processed", 0) + 1
