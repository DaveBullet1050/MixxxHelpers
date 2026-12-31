#!/usr/bin/env python3
import argparse
import os
import sqlite3
import sys
import glob
import subprocess
import random
import math
from datetime import datetime, timezone

SORT_COLUMNS = {
    "bpm": "l.bpm",
    "rating": "l.rating",
    "duration": "l.duration",
    "year": "CAST(NULLIF(l.year, '') AS INTEGER)",
}

def check_db_not_open(db_path: str) -> None:
    """Exit if Mixxx is running or if any process currently has the database file open."""
    real_db_path = os.path.realpath(db_path)

    # 1. Check /proc/*/fd on Linux to see if ANY process holds an open file descriptor to the DB
    for fd_path in glob.glob("/proc/[0-9]*/fd/*"):
        try:
            if os.path.realpath(fd_path) == real_db_path:
                pid = fd_path.split("/")[2]
                try:
                    with open(f"/proc/{pid}/comm", "r") as f:
                        proc_name = f.read().strip()
                except OSError:
                    proc_name = "unknown process"
                print(
                    f"Error: Database '{db_path}' is currently open in '{proc_name}' (PID {pid}). "
                    "Close Mixxx before running this script.",
                    file=sys.stderr,
                )
                sys.exit(1)
        except OSError:
            # Process exited or permission denied on another user's PID
            continue

    # 2. Fallback: explicitly check if a 'mixxx' process is running
    try:
        result = subprocess.run(
            ["pgrep", "-x", "mixxx"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if result.returncode == 0:
            print(
                "Error: Mixxx is currently running. Close Mixxx completely before modifying the database.",
                file=sys.stderr,
            )
            sys.exit(1)
    except FileNotFoundError:
        pass

    # 3. Check for active SQLite journal files and write locks
    for suffix in ("-wal", "-journal"):
        if os.path.exists(db_path + suffix):
            print(
                f"Error: Active SQLite journal '{db_path}{suffix}' detected. "
                "Close Mixxx before running this script.",
                file=sys.stderr,
            )
            sys.exit(1)

    try:
        con = sqlite3.connect(db_path, timeout=0.0)
        con.execute("BEGIN EXCLUSIVE")
        con.rollback()
        con.close()
    except sqlite3.OperationalError:
        print(
            f"Error: Database '{db_path}' is locked by another process.",
            file=sys.stderr,
        )
        sys.exit(1)

def create_timestamped_backup(db_path: str) -> str:
    """Create a safe, consistent SQLite backup with a local timestamp."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{db_path}.{timestamp}.bak"

    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(backup_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    return backup_path


def format_metric(sort_by: str, value) -> str:
    """Format the metric value cleanly for dry-run terminal output."""
    if value is None or value == "":
        return "N/A"
    if sort_by == "bpm":
        return f"{float(value):.1f} BPM"
    if sort_by == "duration":
        total_sec = int(float(value))
        mins, secs = divmod(total_sec, 60)
        return f"{mins}:{secs:02d}"
    if sort_by == "rating":
        stars = int(value)
        return f"{stars}/5"
    return str(value)

def render_bar(value, min_val: float, max_val: float, width: int = 20) -> str:
    """Render a compact visual bar so the wave contour is visible in dry-run output."""
    if value is None or max_val <= min_val:
        return ""
    ratio = (float(value) - min_val) / (max_val - min_val)
    filled = max(1, int(round(ratio * width)))
    return "█" * filled

def generate_triangle_wave(
    db_path: str,
    source_crate: str,
    target_playlist: str,
    cycle_length: int,
    direction: str,
    sort_by: str,
    exclude_zero: bool,
    dry_run: bool,
    randomize: bool,
    jitter_pct: float,
) -> None:
    db_path = os.path.expanduser(db_path)

    if not os.path.isfile(db_path):
        print(f"Error: Database file not found at '{db_path}'", file=sys.stderr)
        sys.exit(1)

    if cycle_length < 4:
        print("Error: --cycle-length must be at least 4.", file=sys.stderr)
        sys.exit(1)

    if dry_run:
        # Open read-only so dry-run works safely even if Mixxx is currently open
        uri = f"file:{db_path}?mode=ro"
        con = sqlite3.connect(uri, uri=True)
    else:
        check_db_not_open(db_path)
        backup_path = create_timestamped_backup(db_path)
        print(f"Backup created: {backup_path}")
        con = sqlite3.connect(db_path, timeout=0.0)

    cur = con.cursor()

    try:
        # 1. Verify the source crate exists
        cur.execute("SELECT id FROM crates WHERE name = ?", (source_crate,))
        crate_row = cur.fetchone()
        if not crate_row:
            print(f"Error: Crate '{source_crate}' not found in database.", file=sys.stderr)
            sys.exit(1)

        # 2. Fetch tracks sorted by the selected metric
        sort_expr = SORT_COLUMNS[sort_by]
        cur.execute(
            f"""
            SELECT ct.track_id, l.artist, l.title, {sort_expr} AS sort_val
            FROM crate_tracks ct
            JOIN library l ON ct.track_id = l.id
            WHERE ct.crate_id = ?
            """,
            (crate_row[0],),
        )
        all_tracks = cur.fetchall()

        if not all_tracks:
            print(f"Error: Crate '{source_crate}' is empty.", file=sys.stderr)
            sys.exit(1)

        # 3. Optionally exclude NULL, empty, or <= 0 values
        skipped_count = 0
        if exclude_zero:
            tracks = [t for t in all_tracks if t[3] is not None and float(t[3]) > 0]
            skipped_count = len(all_tracks) - len(tracks)
            if not tracks:
                print(
                    f"Error: No valid tracks remaining in '{source_crate}' after excluding zero/empty '{sort_by}' values.",
                    file=sys.stderr,
                )
                sys.exit(1)
        else:
            tracks = all_tracks

        # 4. Sort tracks (with optional OS-entropy jitter so nearby tracks swap cleanly across runs)
        rng = random.SystemRandom()
        if randomize:
            rng.shuffle(tracks)
            valid_vals = [float(t[3]) for t in tracks if t[3] is not None]
            val_span = (max(valid_vals) - min(valid_vals)) if len(valid_vals) > 1 else 0.0
            jitter_radius = val_span * (jitter_pct / 100.0)

            tracks.sort(
                key=lambda t: (
                    t[3] is not None,
                    (float(t[3]) + rng.uniform(-jitter_radius, jitter_radius))
                    if t[3] is not None
                    else 0.0,
                )
            )
        else:
            tracks.sort(
                key=lambda t: (
                    t[3] is not None,
                    float(t[3]) if t[3] is not None else 0.0,
                    t[0],
                )
            )

        # 4. Calculate mid-cycle phase offset
        n = len(tracks)


        half = cycle_length // 2
        offset = (cycle_length // 4) if direction == "up" else (3 * (cycle_length // 4))

        wave_heights = [half - abs(((i + offset) % cycle_length) - half) for i in range(n)]
        order = sorted(range(n), key=lambda i: wave_heights[i])

        ordered_tracks = [None] * n
        for rank, slot_idx in enumerate(order):
            ordered_tracks[slot_idx] = tracks[rank]

        # Determine each slot's slope direction from the curve derivative:
        # Within each slope, the tracks are not ordered
        # For a mid-cycle wave starting at sin(0) = 0, cos(2*pi*pos) > 0 is rising, < 0 is falling
        sign = 1.0 if direction == "up" else -1.0
        slot_slopes = []
        for i in range(n):
            pos = (i + 0.5) / cycle_length
            phase = (pos + 0.25) % 1.0
            deriv = sign * (1.0 if phase < 0.5 else -1.0)
            slot_slopes.append("up" if deriv >= 0 else "down")

        # Group contiguous slots with the same slope direction and sort their assigned tracks
        seg_start = 0
        while seg_start < n:
            seg_dir = slot_slopes[seg_start]
            seg_end = seg_start + 1
            while seg_end < n and slot_slopes[seg_end] == seg_dir:
                seg_end += 1

            segment = ordered_tracks[seg_start:seg_end]
            segment.sort(
                key=lambda t: (t[3] is not None, float(t[3]) if t[3] is not None else 0.0),
                reverse=(seg_dir == "down"),
            )
            ordered_tracks[seg_start:seg_end] = segment
            seg_start = seg_end

        skipped_note = f" (skipped {skipped_count} unanalyzed/zero tracks)" if skipped_count else ""

        # 5. Dry-run output with visual wave bar
        if dry_run:
            valid_vals = [float(t[3]) for t in ordered_tracks if t[3] is not None]
            min_v = min(valid_vals) if valid_vals else 0.0
            max_v = max(valid_vals) if valid_vals else 1.0
            rand_note = f"jitter: ±{jitter_pct}%" if randomize else "deterministic"

            print(
                f"\n[DRY RUN] Preview for crate '{source_crate}' -> playlist '{target_playlist}' "
                f"(sort: {sort_by}, cycle: {cycle_length}, slope: {direction}){skipped_note}\n"
            )
            print(f"{'#':<4} | {sort_by.upper():<10} | {'WAVE':<20} | {'ARTIST - TITLE'}")
            print("-" * 85)
            for idx, (tid, artist, title, val) in enumerate(ordered_tracks, start=1):
                artist_str = artist or "Unknown Artist"
                title_str = title or "Unknown Title"
                metric_str = format_metric(sort_by, val)
                bar_str = render_bar(val, min_v, max_v)
                print(f"{idx:<4} | {metric_str:<10} | {bar_str:<20} | {artist_str} - {title_str}")
            print(f"\nTotal tracks: {n}{skipped_note} (no changes written to database)")
            return

        # 6. Ensure target playlist exists and clear old entries
        cur.execute("SELECT id FROM Playlists WHERE name = ?", (target_playlist,))
        row = cur.fetchone()
        if row:
            playlist_id = row[0]
            cur.execute("DELETE FROM PlaylistTracks WHERE playlist_id = ?", (playlist_id,))
        else:
            cur.execute("SELECT IFNULL(MAX(position), 0) + 1 FROM Playlists")
            next_pl_pos = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO Playlists (name, position, hidden, locked) VALUES (?, ?, 0, 0)",
                (target_playlist, next_pl_pos),
            )
            playlist_id = cur.lastrowid

        # 7. Insert re-ordered tracks (Mixxx positions are 1-indexed)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        cur.executemany(
            "INSERT INTO PlaylistTracks (playlist_id, track_id, position, pl_datetime_added) VALUES (?, ?, ?, ?)",
            [(playlist_id, track[0], idx + 1, now) for idx, track in enumerate(ordered_tracks)],
        )

        con.commit()
        print(
            f"Success: Wrote {n} tracks from '{source_crate}' into playlist '{target_playlist}' "
            f"(sort: {sort_by}, cycle length: {cycle_length}, initial slope: {direction}){skipped_note}."
        )

    finally:
        con.close()


def main():
    parser = argparse.ArgumentParser(
        description="Re-order tracks from a Mixxx crate into a mid-cycle triangle wave playlist."
    )
    parser.add_argument(
        "-c", "--crate",
        required=True,
        help="Name of the source Mixxx crate",
    )
    parser.add_argument(
        "-p", "--playlist",
        required=True,
        help="Name of the target Mixxx playlist (created if it doesn't exist)",
    )
    parser.add_argument(
        "-l", "--cycle-length",
        type=int,
        default=32,
        help="Number of tracks per full wave cycle (default: 32; multiples of 4 work best)",
    )
    parser.add_argument(
        "-s", "--sort-by",
        choices=["bpm", "rating", "duration", "year"],
        default="bpm",
        help="Track attribute to build the triangle wave from (default: bpm)",
    )
    parser.add_argument(
        "-d", "--db",
        default="~/.mixxx/mixxxdb.sqlite",
        help="Path to mixxxdb.sqlite (default: ~/.mixxx/mixxxdb.sqlite)",
    )
    parser.add_argument(
        "--direction",
        choices=["up", "down"],
        default="up",
        help="Initial direction from the midpoint: 'up' toward peak or 'down' toward trough (default: up)",
    )
    parser.add_argument(
        "--exclude-zero",
        action="store_true",
        help="Exclude tracks where the sorted metric is 0, empty, or unanalyzed",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the wave order in the terminal without backing up or modifying the database",
    )
    parser.add_argument(
        "--no-random",
        action="store_true",
        help="Disable randomization and sort strictly by exact metric value",
    )
    parser.add_argument(
        "--jitter",
        type=float,
        default=6.0,
        help="Random variation percentage of crate range used to mix up similar tracks (default: 6.0)",
    )

    args = parser.parse_args()
    generate_triangle_wave(
        args.db,
        args.crate,
        args.playlist,
        args.cycle_length,
        args.direction,
        args.sort_by,
        args.exclude_zero,
        args.dry_run,
        not args.no_random,
        args.jitter,
    )


if __name__ == "__main__":
    main()
