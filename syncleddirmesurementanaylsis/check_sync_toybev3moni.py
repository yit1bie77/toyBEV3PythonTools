import sqlite3
import csv
import cv2
import os
import numpy as np
import argparse
import json
import re

def _discover_cams(json_data: dict) -> list:
    """Discover camera keys from JSON config robustly.
    Prefers top-level dict keys that themselves are dicts (per-camera configs).
    """
    if not isinstance(json_data, dict):
        return []
    cams = [k for k, v in json_data.items() if isinstance(v, dict)]
    return cams


def _resolve_cam_folder(base_path: str, cam_key: str, conf: dict) -> str:
    """Resolve the folder containing images for a camera.
    Tries `rel_path`, then falls back to searching subfolders matching `cam_key` or `rel_path`,
    and also checks for a nested `export_dir`.
    Returns an existing directory path or an empty string if not found.
    """
    rel_path = conf.get("rel_path", "") or ""
    candidates = []
    if rel_path:
        candidates.append(rel_path)
    if cam_key:
        candidates.append(cam_key)

    # 1) Direct candidates
    for cand in candidates:
        p = os.path.join(base_path, cand)
        if os.path.isdir(p):
            return p
        p_exp = os.path.join(p, "export_dir")
        if os.path.isdir(p_exp):
            return p_exp

    # 2) Search subfolders by partial match
    try:
        subdirs = [d for d in os.listdir(base_path) if os.path.isdir(os.path.join(base_path, d))]
    except Exception:
        subdirs = []
    keys = [s.lower() for s in candidates if s]
    for d in subdirs:
        dl = d.lower()
        if any(k in dl for k in keys):
            p = os.path.join(base_path, d)
            if os.path.isdir(p):
                return p
            p_exp = os.path.join(p, "export_dir")
            if os.path.isdir(p_exp):
                return p_exp

    return ""


def main(args):
    path_to_files = args.inputpath
    json_data = read_json_file(args.json)
    timestamps = {}

    if not json_data:
        return

    cams = _discover_cams(json_data)
    if not cams:
        print("Error: No camera entries found in JSON. Provide per-camera objects at the top level.")
        return
    ref_key = cams[0]

    if not args.debug:
        for cam in cams:
            timestamps_temp = None
            print(f"Processing {cam}")
            print(f"*************************************************************")

            conf = json_data.get(cam, {})
            if conf.get("ref"):
                ref_key = cam

            cam_type = conf.get("type", "image")
            full_path = _resolve_cam_folder(path_to_files, cam, conf)
            print(f"[info] Resolved path for {cam}: {full_path if full_path else '(not found)'}")
            if cam_type == "image" and os.path.isdir(full_path):
                px = int(conf.get('pixel_x', 0))
                py = int(conf.get('pixel_y', 0))
                pixel_roi = (px, py, 10, 7)
                bright = float(conf.get('brightness', 0))
                timestamps_temp = get_timestamps_from_images(full_path, pixel_roi, bright)
            elif cam_type == "db3":
                # For db3, resolve exact file path similarly
                db3_path = os.path.join(path_to_files, conf.get("rel_path", "")) if conf.get("rel_path") else ""
                if db3_path and os.path.isfile(db3_path):
                    timestamps_temp = get_timestamps_from_db3(db3_path)
            else:
                print(f"Path not found for cam '{cam}'. Tried rel_path='{conf.get('rel_path','')}'.")

            if timestamps_temp:
                timestamps[cam] = timestamps_temp
                print(f"[info] {cam}: LED hits collected = {len(timestamps_temp)}")
            else:
                print(f"[warn] {cam}: No LED hits collected")

        with open(args.outputpath, 'w', newline='') as file:
            writer = csv.writer(file, delimiter=';')
            # Header: ref timestamp, other timestamps, then pairwise diffs
            temp = [f"{ref_key} Timestamp [ns]"]
            others = [c for c in cams if c != ref_key]
            print(f"[info] Reference camera: {ref_key}")
            for cam in cams:
                print(f"[info] {cam}: hits={len(timestamps.get(cam, []))}")
            for cam in others:
                temp.append(f"{cam} Timestamp [ns]")
            # Differences: other vs ref
            for cam in others:
                temp.append(f"diff between {cam} to {ref_key} [ms]")
            # Differences between non-ref cams (pairwise)
            if len(others) >= 2:
                # Special-case: ensure last column is 'a2 - a1' in header order
                if len(others) == 2 and {"toybev3a1", "toybev3a2"}.issubset(set(others)):
                    temp.append("diff between toybev3a2 to toybev3a1 [ms]")
                else:
                    for i in range(len(others)):
                        for j in range(i + 1, len(others)):
                            a, b = others[i], others[j]
                            temp.append(f"diff between {a} to {b} [ms]")
            writer.writerow(temp)

            tol_ns = 450_000_000  # 0.45s tolerance for matching
            for ts_ref in timestamps.get(ref_key, []):
                ref_ns = ts_ref[0]
                row = [ref_ns]
                matched = {}
                for cam in others:
                    val = next((ts[0] for ts in timestamps.get(cam, []) if abs(ref_ns - ts[0]) < tol_ns), None)
                    matched[cam] = val
                    row.append(val if val is not None else "")
                # Differences other vs ref
                for cam in others:
                    val = matched.get(cam)
                    row.append(((val - ref_ns) / 1e6) if val is not None else "")
                # Pairwise differences between others
                if len(others) >= 2:
                    # Special-case: compute a2 - a1 (positive expected) as the last column
                    if len(others) == 2 and {"toybev3a1", "toybev3a2"}.issubset(set(others)):
                        va = matched.get("toybev3a1")
                        vb = matched.get("toybev3a2")
                        row.append(((vb - va) / 1e6) if va is not None and vb is not None else "")
                    else:
                        for i in range(len(others)):
                            for j in range(i + 1, len(others)):
                                a, b = others[i], others[j]
                                va, vb = matched.get(a), matched.get(b)
                                row.append(((va - vb) / 1e6) if va is not None and vb is not None else "")
                writer.writerow(row)
            print(f"[done] Wrote CSV to {args.outputpath}")

    else:
        # First, show matching overview across cameras
        _debug_list_matches(path_to_files, cams, json_data, max_rows=21, tol_ns=450_000_000)

        for cam in cams:
            print(f"Processing {cam}")
            print(f"*************************************************************")
            conf = json_data.get(cam, {})
            cam_type = conf.get("type", "image")
            full_path = _resolve_cam_folder(path_to_files, cam, conf)
            if cam_type == "image" and os.path.isdir(full_path):
                px = int(conf.get('pixel_x', 0))
                py = int(conf.get('pixel_y', 0))
                pixel_roi = (px, py, 10, 7)  # width/height ignored for single-pixel brightness
                bright = float(conf.get('brightness', 0))  # threshold not used in debug point mode
                test_samples(full_path, pixel_roi, bright, 21)


def _parse_framecount(filename: str) -> int:
    """Extract leading numeric 'framecount' before the first '_' in filename.
    Example: '12_1768490983565737375.png' -> 12
    Returns -1 if not found.
    """
    m = re.match(r"^(\d+)_", filename)
    if m:
        try:
            return int(m.group(1))
        except Exception:
            return -1
    return -1


def _list_sorted_pngs_by_framecount(folder: str) -> list:
    """List PNG files sorted by the numeric framecount parsed from their names."""
    files = [f for f in os.listdir(folder) if f.lower().endswith('.png')]
    keyed = []
    for f in files:
        fc = _parse_framecount(f)
        if fc >= 0:
            keyed.append((fc, f))
    keyed.sort(key=lambda x: x[0])
    return [f for _, f in keyed]


def _parse_filename_info(filename: str):
    """Parse (framecount, timestamp_ns) from 'framecount_timestamp*.png'. Returns (fc, ts) or (None, None)."""
    m = re.match(r"^(\d+)_([0-9]+)", filename)
    if not m:
        return None, None
    try:
        fc = int(m.group(1))
        ts = int(m.group(2))
        return fc, ts
    except Exception:
        return None, None


def _list_sorted_info_by_framecount(folder: str):
    """Return list of dicts with frame info sorted by framecount: {fc, ts, file, path}."""
    out = []
    for f in os.listdir(folder):
        if not f.lower().endswith('.png'):
            continue
        fc, ts = _parse_filename_info(f)
        if fc is None or ts is None:
            continue
        out.append({"fc": fc, "ts": ts, "file": f, "path": os.path.join(folder, f)})
    out.sort(key=lambda d: d["fc"]) 
    return out


def _debug_list_matches(base_path: str, cams: list, json_data: dict, max_rows: int = 21, tol_ns: int = 450_000_000):
    """Print a compact table of matched frames across cameras based on nearest timestamp within tolerance.
    Each camera list is sorted by framecount first. Reference camera is the one with 'ref': true or the first listed.
    """
    # Choose reference cam
    ref_key = None
    for cam in cams:
        if json_data.get(cam, {}).get("ref"):
            ref_key = cam
            break
    if ref_key is None:
        ref_key = cams[0]

    # Build per-cam frame lists
    per_cam = {}
    for cam in cams:
        conf = json_data.get(cam, {})
        folder = _resolve_cam_folder(base_path, cam, conf)
        if not folder:
            print(f"[match] Could not resolve folder for cam '{cam}'")
            continue
        infos = _list_sorted_info_by_framecount(folder)
        if not infos:
            print(f"[match] No PNGs found for cam '{cam}' at {folder}")
            continue
        per_cam[cam] = infos

    if ref_key not in per_cam:
        print(f"[match] Reference cam '{ref_key}' has no frames; cannot match.")
        return

    others = [c for c in cams if c != ref_key and c in per_cam]
    if not others:
        print("[match] No other cameras with frames to match.")
        return

    print("[match] Reference:", ref_key)
    print("[match] Showing up to", max_rows, "rows; tolerance:", tol_ns, "ns")
    # Header
    header = ["ref_fc", "ref_ts", "ref_file"]
    for cam in others:
        header += [f"{cam}_fc", f"{cam}_ts", f"{cam}_dt_ms", f"{cam}_file"]
    print(";".join(header))

    # Match
    ref_list = per_cam[ref_key]
    for item in ref_list[:max_rows]:
        ref_ts = item["ts"]
        row = [str(item["fc"]), str(ref_ts), item["file"]]
        for cam in others:
            # nearest by absolute timestamp difference within tolerance
            best = None
            best_dt = None
            for it in per_cam[cam]:
                dt = abs(it["ts"] - ref_ts)
                if dt <= tol_ns and (best_dt is None or dt < best_dt):
                    best = it
                    best_dt = dt
            if best is None:
                row += ["", "", "", ""]
            else:
                dt_ms = (best["ts"] - ref_ts) / 1e6
                row += [str(best["fc"]), str(best["ts"]), f"{dt_ms:.3f}", best["file"]]
        print(";".join(row))


def test_samples(path_to_dfc_images, pixel_roi, bright_threshold, nr):
    """Debug: compute brightness at the single configured pixel for first N PNGs sorted by framecount."""
    sorted_pngs = _list_sorted_pngs_by_framecount(path_to_dfc_images)
    take = sorted_pngs[:nr]
    if not take:
        print("No PNGs found with parsable framecount.")
        return False
    x, y = pixel_roi[0], pixel_roi[1]
    for file in take:
        img_path = os.path.join(path_to_dfc_images, file)
        img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
        if img is None:
            print(f"Warning: Could not read image {file}")
            continue
        ih, iw = img.shape[:2]
        if not (0 <= x < iw and 0 <= y < ih):
            print(f"Warning: pixel ({x},{y}) out of bounds for {file} (image size {iw}x{ih})")
            continue
        brightness_value = int(img[y, x])
        print(f"Image: {file}, framecount={_parse_framecount(file)}, brightness={brightness_value}")
    return True


def get_timestamps_from_db3(db3_file):
    """Retrieve timestamps from a db3 database where quality is 1."""
    conn = sqlite3.connect(db3_file)
    c = conn.cursor()
    c.execute("SELECT sample_timestamp_ns FROM recording_dtrack_body WHERE quality = 1 AND body_id = 1")
    timestamps = c.fetchall()
    conn.close()
    return timestamps


def get_timestamps_from_images(path_to_dfc_images, pixel_roi, bright_threshold):
    """Retrieve timestamps from images where single-pixel brightness exceeds a threshold.
    Files are sorted by framecount parsed from filename: 'framecount_timestamp'.
    Uses brightness at (pixel_x, pixel_y) to match debug behavior.
    """
    timestamps = []
    files = _list_sorted_pngs_by_framecount(path_to_dfc_images)
    print(f"[scan] {path_to_dfc_images}: found {len(files)} PNGs (sorted by framecount)")

    # Optional frame range (inclusive indices)
    start_frame = 0
    end_frame = len(files) - 1 if files else -1

    for i, file in enumerate(files):
        if i < start_frame or i > end_frame:
            continue
        img_path = os.path.join(path_to_dfc_images, file)
        img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
        if img is None:
            print(f"Warning: Could not read image {file}")
            continue
        x, y, w, h = pixel_roi
        ih, iw = img.shape[:2]
        # Single-pixel brightness (same as debug)
        if not (0 <= x < iw and 0 <= y < ih):
            continue
        brightness_value = int(img[y, x])
        if brightness_value > bright_threshold:
            # Expect filenames like '<framecount>_<timestamp_ns>.png'
            parts = file.split("_")
            if len(parts) >= 2:
                ts_part = parts[1].split(".")[0]
                try:
                    ts = int(ts_part)  # timestamp already in ns
                except Exception:
                    # Fallback: try float seconds * 1e9
                    try:
                        ts = int(float(ts_part) * 1e9)
                    except Exception:
                        ts = 0
                timestamps.append([ts, brightness_value])
                if len(timestamps) <= 5:
                    print(f"[hit] {file}: px=({x},{y}) val={brightness_value}, ts_ns={ts}")

    print(f"Processed frames {start_frame} to {end_frame}")
    print(f"[summary] LED hits: {len(timestamps)} of {len(files)} files (threshold={bright_threshold})")
    return timestamps


def read_json_file(file_path):
    """Reads a JSON configuration file."""
    try:
        with open(file_path, 'r') as file:
            return json.load(file)
    except FileNotFoundError:
        print(f"File not found: {file_path}")
    except json.JSONDecodeError as e:
        print(f"Error decoding JSON in file {file_path}: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
    return None


def main_cli():
    parser = argparse.ArgumentParser(description="Check synchronization between cameras")
    parser.add_argument('-i', '--inputpath', required=True, type=str, help="Path to input directory")
    parser.add_argument('-j', '--json', required=False, default="conf/config.json", type=str, help="Path to config JSON")
    parser.add_argument('-o', '--outputpath', required=False, default="timestamps.csv", type=str, help="Path to output CSV")
    parser.add_argument('-d', '--debug', action='store_true', help="Enable debug mode")

    args = parser.parse_args()
    main(args)


if __name__ == "__main__":
    main_cli()