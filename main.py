import argparse
import sys
import time

import config  # validates env vars at import time
from youtube_client import get_api_service, get_channel_id, iter_all_videos, get_oauth_service, update_video_metadata
from processor import process_video


def main():
    parser = argparse.ArgumentParser(
        description="Analyze a YouTube channel: extract transcripts, generate titles, descriptions, and highlights."
    )
    parser.add_argument("channel", help="YouTube channel handle (e.g. @mkbhd) or username")
    parser.add_argument("--limit", type=int, default=None, metavar="N", help="Stop after N videos (useful for testing)")
    parser.add_argument("--delay", type=float, default=1.0, metavar="SECS", help="Seconds to wait between videos (default: 1.0)")
    parser.add_argument("--output-dir", default=None, help="Override output directory (default: ./output)")
    parser.add_argument("--update", action="store_true", help="Push generated title and description back to YouTube via OAuth")
    parser.add_argument("--credentials", default="credentials.json", help="OAuth credentials JSON file (default: credentials.json)")
    parser.add_argument("--token", default="token.json", help="OAuth token cache file (default: token.json)")
    args = parser.parse_args()

    if args.output_dir:
        from pathlib import Path
        import config as _config
        _config.OUTPUT_DIR = Path(args.output_dir)

    # Build services
    try:
        api_service = get_api_service(config.YOUTUBE_API_KEY)
    except Exception as e:
        print(f"Error building YouTube API service: {e}", file=sys.stderr)
        sys.exit(1)

    oauth_service = None
    if args.update:
        print("OAuth required for --update. Setting up...", flush=True)
        try:
            oauth_service = get_oauth_service(args.credentials, args.token)
            print("OAuth authenticated.", flush=True)
        except FileNotFoundError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"OAuth setup failed: {e}", file=sys.stderr)
            sys.exit(1)

    # Resolve channel
    print(f"Looking up channel: {args.channel}", flush=True)
    try:
        channel_id = get_channel_id(api_service, args.channel)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"YouTube API error: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"Channel ID: {channel_id}", flush=True)
    if args.limit:
        print(f"Limit: first {args.limit} videos", flush=True)
    print(flush=True)

    update_fn = None
    if oauth_service is not None:
        def update_fn(video_id, title, description):
            update_video_metadata(oauth_service, video_id, title, description)

    stats = {"processed": 0, "skipped": 0, "errors": 0, "already_done": 0}
    count = 0

    try:
        for video in iter_all_videos(api_service, channel_id):
            count += 1
            stats["_counter"] = count
            process_video(video, args.channel, None, stats, update_fn=update_fn)

            if args.limit and count >= args.limit:
                print(f"\nReached --limit {args.limit}, stopping.", flush=True)
                break

            if count % 1 == 0:  # sleep after every video
                time.sleep(args.delay)

    except KeyboardInterrupt:
        print("\nInterrupted by user.", flush=True)
    except Exception as e:
        print(f"\nFatal error: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"\n{'='*50}")
    print(f"Done. Processed {count} video(s).")
    print(f"  Analyzed:        {stats.get('processed', 0)}")
    print(f"  Skipped (no transcript): {stats.get('skipped', 0)}")
    print(f"  Already done:    {stats.get('already_done', 0)}")
    print(f"  Errors:          {stats.get('errors', 0)}")


if __name__ == "__main__":
    main()
