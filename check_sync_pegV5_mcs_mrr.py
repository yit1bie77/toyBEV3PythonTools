import sqlite3
import csv
import cv2
import os
import numpy as np
import argparse
import json

def main(args):
    path_to_files = args.inputpath
    json_data = read_json_file(args.json)
    timestamps = {}

    if not json_data:
        return

    cams = ["pegasus", "s_cam", "a_cam"]
    ref_key = cams[0]  # Default reference camera is pegV5

    if not args.debug:
        for cam in cams:
            timestamps_temp = None
            print(f"Processing {cam}")
            print(f"*************************************************************")
            
            if json_data[cam]["ref"]:
                ref_key = cam

            if json_data[cam]["type"] == "image" and os.path.isdir(os.path.join(path_to_files, json_data[cam]["rel_path"])):
                pixel_roi = (json_data[cam]['pixel_x'], json_data[cam]['pixel_y'], 10, 7) 
                timestamps_temp = get_timestamps_from_images(
                    os.path.join(path_to_files, json_data[cam]['rel_path']), 
                    pixel_roi, json_data[cam]['brightness']
                )
            elif json_data[cam]["type"] == "db3" and os.path.isfile(os.path.join(path_to_files, json_data[cam]["rel_path"])):
                timestamps_temp = get_timestamps_from_db3(os.path.join(path_to_files, json_data[cam]["rel_path"]))
            else:
                print(f"Path {os.path.join(path_to_files, json_data[cam]['rel_path'])} does not exist. Cannot process it.")
            
            if timestamps_temp:
                timestamps[cam] = timestamps_temp

        with open(args.outputpath, 'w', newline='') as file:
            writer = csv.writer(file, delimiter=';')
            temp = [f"{ref_key} Timestamp [ns]"]

            for cam in cams:
                if cam != ref_key:
                    temp.append(f"{cam} Timestamp [ns]")

            # Add the three calculated columns in milliseconds
            if "s_cam" in cams:
                temp.append("diff between s_cam to pegV5 [ms]")
            if "a_cam" in cams:
                temp.append("diff between a_cam to pegV5 [ms]")
            if "a_cam" in cams and "s_cam" in cams:
                temp.append("diff between a_cam to s_cam [ms]")

            writer.writerow(temp)

            for ts_ref in timestamps[ref_key]:
                ts_temp = [ts_ref[0]]

                for cam in cams:
                    if cam != ref_key:
                        ts_temp.append(next((ts[0] for ts in timestamps[cam] if abs(ts_ref[0] - ts[0]) < 450000000), ""))

                # Compute differences in milliseconds
                ts_s_cam = next((ts[0] for ts in timestamps.get("s_cam", []) if abs(ts_ref[0] - ts[0]) < 450000000), None)
                ts_a_cam = next((ts[0] for ts in timestamps.get("a_cam", []) if abs(ts_ref[0] - ts[0]) < 450000000), None)

                if ts_s_cam is not None:
                    ts_temp.append((ts_s_cam - ts_ref[0]) / 1e6)  # Convert ns to ms
                else:
                    ts_temp.append("")

                if ts_a_cam is not None:
                    ts_temp.append((ts_a_cam - ts_ref[0]) / 1e6)  # Convert ns to ms
                else:
                    ts_temp.append("")

                if ts_a_cam is not None and ts_s_cam is not None:
                    ts_temp.append((ts_a_cam - ts_s_cam) / 1e6)  # Convert ns to ms
                else:
                    ts_temp.append("")

                writer.writerow(ts_temp)

    else:
        for cam in cams:
            print(f"Processing {cam}")
            print(f"*************************************************************")
            if json_data[cam]["type"] == "image" and os.path.isdir(os.path.join(path_to_files, json_data[cam]["rel_path"])):
                pixel_roi = (json_data[cam]['pixel_x'], json_data[cam]['pixel_y'], 10, 7)
                test_samples(os.path.join(args.inputpath, json_data[cam]['rel_path']), pixel_roi, json_data[cam]["brightness"], 21)


def test_samples(path_to_dfc_images, pixel_roi, bright_threshold, nr):
    """Test samples for brightness levels in images."""
    for file in sorted(os.listdir(path_to_dfc_images))[:nr]:
        if file.endswith(".png"):
            img = cv2.imread(os.path.join(path_to_dfc_images, file), cv2.IMREAD_GRAYSCALE)
            if img is None:
                print(f"Warning: Could not read image {file}")
                continue
            avg_brightness = np.mean(img[pixel_roi[1]:pixel_roi[1] + pixel_roi[3], pixel_roi[0]:pixel_roi[0] + pixel_roi[2]])
            print(f"Image: {file}, Brightness: {avg_brightness}")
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
    """Retrieve timestamps from images where brightness exceeds a threshold, processing frames 58-290."""
    timestamps = []
    files = sorted(os.listdir(path_to_dfc_images))
    
    # Frame range configuration
    start_frame = 0
    end_frame = 300
    frame_range = [start_frame, end_frame]
    
    # Process only frames in the specified range (convert to 0-based indexing)
    for i, file in enumerate(files):
        if start_frame <= i <= end_frame and file.endswith(".png"):
            img = cv2.imread(os.path.join(path_to_dfc_images, file), cv2.IMREAD_GRAYSCALE)
            if img is None:
                print(f"Warning: Could not read image {file}")
                continue
            avg_brightness = np.mean(img[pixel_roi[1]:pixel_roi[1] + pixel_roi[3], pixel_roi[0]:pixel_roi[0] + pixel_roi[2]])
            if avg_brightness > bright_threshold:
                print(f"Found brightness match at {file} (frame {i})")
                ts = file.split("_")[1]
                ts = float(ts.split(".")[0]) * 1e6  # Convert seconds to nanoseconds
                timestamps.append([ts, avg_brightness])
    
    print(f"Processed frames {start_frame} to {end_frame}")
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