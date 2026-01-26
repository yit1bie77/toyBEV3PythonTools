import os
import sys
from typing import Optional

# Set this to the parquet file name placed in this folder.
# If left as None, the script will auto-detect the first .parquet file here.
#ohc/a1/a2
PARQUET_FILE = r"\\abtvdfs2.de.bosch.com\ismdfs\ilm\abt\IMS\Platform\30_Pretest\toyotaBEV3\SyncLEDDir\20260126\Data\sequence_id=20260126T153926"  # Can be a folder (scan recursively) or a single .parquet path
# Set to a folder name like "PNGs" to create it under the PARQUET_FILE scan root,
# or set to an absolute path to write there directly.
ExportPNG_folder = "PNGs"
# Number of rows to preview; set to 0 to avoid printing any data
HEAD_N = 0
# Analyze the first row's data payload without dumping large content
ANALYZE_DATA = True
# Export all frames in `data` column to PNG files under per-parquet subfolder
EXPORT_FRAMES = True
EXPORT_LIMIT: Optional[int] = None  # e.g., 100 to stop after N saved frames

# Note: filenames use a sequential image_id (0,1,2,...) plus timestamp


def _find_local_parquet(folder: str) -> str:
	if PARQUET_FILE:
		# If PARQUET_FILE is absolute (including UNC), use it; else resolve relative to folder
		return PARQUET_FILE if os.path.isabs(PARQUET_FILE) else os.path.join(folder, PARQUET_FILE)
	for name in os.listdir(folder):
		if name.lower().endswith(".parquet"):
			return os.path.join(folder, name)
	return ""


def _iter_parquet_files(path: str):
	"""Yield absolute paths to all .parquet files. If `path` is a file, yield it; if directory, walk recursively."""
	if os.path.isfile(path) and path.lower().endswith(".parquet"):
		yield path
		return
	if os.path.isdir(path):
		for root, dirs, files in os.walk(path):
			for f in files:
				if f.lower().endswith(".parquet"):
					yield os.path.join(root, f)


def _export_subfolder_name(parquet_filename: str) -> str:
	"""Derive export subfolder name from parquet filename.
	- Toyota cameras (second token starts with 'toy'): keep current convention — use the part between the first and second '_'.
	- Alvium (or files with richer prefixes): use everything before the 'image' token, i.e., join tokens from the start up to (but not including) 'image'.
	  This captures multi-part camera identifiers like 'alvium_driver_upper_apillar'.
	Falls back to 'exports' if not parsable.
	"""
	base = os.path.basename(parquet_filename)
	parts = base.split("_")
	if len(parts) < 2:
		return "exports"

	second = parts[1].lower()
	# If explicitly a Toyota-style name (e.g., 'toybev3a1'), keep using parts[1]
	if second.startswith("toy"):
		return parts[1]

	# Otherwise, if the filename contains an 'image_*' segment, join everything before 'image'
	# Tokens typically look like: '<prefix>_<camid...>_image_<type>_<idx>.parquet'
	# We search for the 'image' token position and join parts[0:image_idx]
	try:
		image_idx = next(i for i, p in enumerate(parts) if p.lower() == "image")
		if image_idx >= 1:
			seg = "_".join(parts[0:image_idx])
			if seg:
				return seg
	except StopIteration:
		pass

	# Fallback to the second token
	return parts[1] if parts[1] else "exports"



def _print_schema_pyarrow(pf):
	print("Schema:")
	# Prefer Arrow schema for friendly name:type output
	try:
		arrow_schema = pf.schema_arrow
		for field in arrow_schema:
			nullable = "?" if field.nullable else ""
			print(f" - {field.name}: {field.type}{nullable}")
		return
	except Exception:
		pass

	# Fallback to printing the Parquet schema as string
	try:
		print(str(pf.schema))
	except Exception:
		print("(Unable to display schema)`) ")


def _print_columns_list(pf):
	# Print just the column names in order
	try:
		arrow_schema = pf.schema_arrow
		names = [field.name for field in arrow_schema]
	except Exception:
		try:
			names = list(pf.schema.names)
		except Exception:
			names = []
	if names:
		print("Columns List:")
		for n in names:
			print(f" - {n}")


def _hex_prefix(b: bytes, n: int = 32) -> str:
	return " ".join(f"{x:02x}" for x in (b[:n] if b else b""))


def _detect_signature(b: bytes) -> str:
	if not b:
		return "empty/none"
	# Common signatures
	if b.startswith(b"\xff\xd8\xff"):
		return "jpeg"
	if b.startswith(b"\x89PNG\r\n\x1a\n"):
		return "png"
	if b.startswith(b"BM"):
		return "bmp"
	if b.startswith(b"II\x2a\x00"):
		return "tiff (little-endian)"
	if b.startswith(b"MM\x00\x2a"):
		return "tiff (big-endian)"
	# Raw patterns: YUV/mono/rgb often have no header; we try a heuristic
	return "unknown/raw"


def _analyze_data_pyarrow(pf):
	# Read only needed columns from the first row group
	try:
		import pyarrow as pa
		target_cols = [
			"data",
			"width",
			"height",
			"step",
			"encoding",
		]
		available = set(pf.schema.names)
		cols = [c for c in target_cols if c in available]
		table = pf.read_row_group(0, columns=cols) if pf.metadata and pf.metadata.num_row_groups > 0 else pf.read(columns=cols)
		if table.num_rows == 0:
			print("Data Analysis: no rows available in first group")
			return
		# Convert first row to pandas for convenience
		df = table.slice(0, 1).to_pandas()
		width = int(df.get("width", [0])[0] or 0)
		height = int(df.get("height", [0])[0] or 0)
		step = int(df.get("step", [0])[0] or 0)
		enc = str(df.get("encoding", [""])[0] or "")
		payload = df.get("data", [b""])[0]
		if isinstance(payload, memoryview):
			payload = payload.tobytes()
		elif isinstance(payload, pa.Buffer):
			payload = bytes(payload)

		print("Data Column Analysis (first row):")
		print(f" - encoding: {enc or '(unknown)'}")
		print(f" - width x height: {width} x {height}")
		print(f" - step (row stride): {step}")
		actual_len = len(payload) if payload is not None else 0
		expected_len = height * step if height and step else 0
		print(f" - data length: {actual_len:,} bytes")
		if expected_len:
			print(f" - expected (height*step): {expected_len:,} bytes")
			if actual_len == expected_len:
				print(" - length check: matches expected (likely raw pixels)")
			else:
				print(" - length check: differs (may be compressed or padded)")
		sig = _detect_signature(payload[:16] if payload else b"")
		print(f" - signature: {sig}")
		print(f" - first 32 bytes (hex): { _hex_prefix(payload, 32) }")
		return
	except Exception as e:
		print("Warning: data analysis failed:", e)


def _export_frames_pyarrow(pf, out_dir: str, limit: Optional[int] = None):
	try:
		from PIL import Image
		import numpy as np
	except Exception:
		print("Error: exporting images requires Pillow and NumPy. Install with:\n  pip install pillow numpy", file=sys.stderr)
		return

	md = pf.metadata
	if md is None:
		print("No metadata found; cannot iterate row groups reliably.")
		return

	os.makedirs(out_dir, exist_ok=True)
	# Required columns for export
	cols = ["data", "width", "height", "step", "encoding", "timestamp_ns", "is_bigendian"]
	available = set(pf.schema.names)
	cols = [c for c in cols if c in available]
	has_ts = "timestamp_ns" in cols
	if "data" not in cols or "width" not in cols or "height" not in cols or "step" not in cols or "encoding" not in cols or not has_ts:
		print("Error: required columns missing for export (need data,width,height,step,encoding,timestamp_ns)", file=sys.stderr)
		return

	# Use a sequential image_id counter for filenames; ignore dataset ID columns
	id_col = None

	def save_one(payload: bytes, width: int, height: int, step: int, enc: str, ts_ns: int, id_token: Optional[str], is_be: Optional[bool]):
		enc_norm = (enc or "").upper()
		if payload is None:
			return False
		row_bytes = step if step else 0
		if not (width and height and row_bytes):
			return False
		# Heuristics for number of channels
		if enc_norm in ("MONO8", "8UC1", "L"):
			channels = 1
			dtype = np.uint8
			mode = "L"
		elif enc_norm in ("RGB8", "RGB"):
			channels = 3
			dtype = np.uint8
			mode = "RGB"
		elif enc_norm in ("BGR8", "BGR"):
			channels = 3
			dtype = np.uint8
			mode = "BGR"  # we'll swap to RGB after slicing
		else:
			# Unsupported encoding for now
			return False

		row_payload = width * channels
		required = height * row_bytes
		if len(payload) < required:
			return False
		# Build 2D buffer with padding, then crop to actual pixels
		buf = np.frombuffer(payload[: required], dtype=dtype)
		buf2d = buf.reshape(height, row_bytes)
		cropped = buf2d[:, :row_payload]
		if channels == 1:
			img2d = cropped.reshape(height, width)
			im = Image.fromarray(img2d, "L")
		else:
			img3d = cropped.reshape(height, width, channels)
			if mode == "BGR":
				img3d = img3d[..., ::-1]
			im = Image.fromarray(img3d, "RGB")
		if id_token is not None:
			out_name = f"{id_token}_{int(ts_ns)}.png"
		else:
			out_name = f"{int(ts_ns)}.png"
		out_path = os.path.join(out_dir, out_name)
		if not os.path.exists(out_path):
			try:
				im.save(out_path, format="PNG", compress_level=1)
			except KeyboardInterrupt:
				raise
			except Exception as e:
				print(f"Warning: failed to save {out_name}: {e}")
				return False
		return True

	saved = 0
	debug_prints_left = 3
	seq_id = 0
	if debug_prints_left:
		print("[export] Using sequential image_id starting at 0 for filenames")
		debug_prints_left -= 1
	for rg in range(md.num_row_groups):
		table = pf.read_row_group(rg, columns=cols)
		data_col = table.column("data").to_pylist()
		widths = table.column("width").to_pylist()
		heights = table.column("height").to_pylist()
		steps = table.column("step").to_pylist()
		encs = table.column("encoding").to_pylist()
		ts_list = table.column("timestamp_ns").to_pylist() if has_ts else [0] * len(data_col)
		# no dataset id list; we use sequential image_id
		# id_list = [None] * len(data_col)
		is_be = table.column("is_bigendian").to_pylist() if "is_bigendian" in cols else [None] * len(data_col)
		for i in range(len(data_col)):
			# Use the current sequential image_id as the token
			id_token = str(seq_id)
			ok = save_one(
				data_col[i],
				int(widths[i] or 0),
				int(heights[i] or 0),
				int(steps[i] or 0),
				str(encs[i] or ""),
				int(ts_list[i] or 0),
				id_token,
				bool(is_be[i]) if is_be[i] is not None else None,
			)
			if ok:
				saved += 1
				seq_id += 1
				if saved % 25 == 0:
					print(f"  Saved {saved} images...")
				if limit and saved >= limit:
					print(f"Stopped after reaching limit {limit} images.")
					print(f"Images saved to: {out_dir}")
					return

	print(f"Done. Saved {saved} images to: {out_dir}")


def _print_file_summary(pf):
	try:
		md = pf.metadata
		if md is None:
			return
		rows = sum(md.row_group(i).num_rows for i in range(md.num_row_groups))
		print("Summary:")
		try:
			print(f" - Created By: {md.created_by}")
		except Exception:
			pass
		print(f" - Row Groups: {md.num_row_groups}")
		print(f" - Total Rows: {rows:,}")
		try:
			cols = len(pf.schema)
			print(f" - Columns: {cols}")
		except Exception:
			pass
		# Show schema metadata keys only (not values)
		try:
			arrow_schema = pf.schema_arrow
			if arrow_schema.metadata:
				keys = list(arrow_schema.metadata.keys())
				keys_str = ", ".join(k.decode("utf-8", errors="ignore") for k in keys)
				print(f" - Schema Metadata Keys: {keys_str}")
		except Exception:
			pass
	except Exception:
		pass


def main():
	folder = os.path.dirname(os.path.abspath(__file__))
	start_path = _find_local_parquet(folder)

	if not start_path:
		print("Error: No .parquet file or scan folder found. Set PARQUET_FILE or place a file here.", file=sys.stderr)
		sys.exit(1)
	if not os.path.exists(start_path):
		print(f"Error: Path not found: {start_path}", file=sys.stderr)
		sys.exit(1)

	# Determine base output directory for PNGs
	if ExportPNG_folder:
		# If absolute, use directly; else create under the scan root (folder or file's directory)
		if os.path.isabs(str(ExportPNG_folder)):
			export_base = ExportPNG_folder
		else:
			scan_root = start_path if os.path.isdir(start_path) else os.path.dirname(start_path)
			export_base = os.path.join(scan_root, str(ExportPNG_folder))
	else:
		export_base = None

	# Iterate all parquet files
	files = list(_iter_parquet_files(start_path))
	if not files:
		print(f"No .parquet files found under: {start_path}")
		sys.exit(1)

	try:
		import pyarrow.parquet as pq
	except ImportError:
		print("Error: pyarrow is required. Install with: pip install pyarrow", file=sys.stderr)
		sys.exit(1)

	for path in files:
		print("File:", os.path.basename(path))
		try:
			size = os.path.getsize(path)
			print("Size:", f"{size:,}", "bytes")
		except Exception:
			pass

		try:
			pf = pq.ParquetFile(path)
		except Exception as e:
			print(f"Warning: failed to open parquet {path}: {e}")
			continue

		_print_file_summary(pf)
		print()
		_print_schema_pyarrow(pf)
		print()
		_print_columns_list(pf)

		if ANALYZE_DATA:
			print()
			_analyze_data_pyarrow(pf)

		if EXPORT_FRAMES:
			print()
			# Save under '<ExportPNG_folder>/<segment>' based on camera naming convention
			segment = _export_subfolder_name(path)
			base_out = export_base if export_base else os.path.dirname(path)
			out_folder = os.path.join(base_out, segment)
			print(f"Exporting images to: {out_folder}")
			_export_frames_pyarrow(pf, out_folder, EXPORT_LIMIT)

		# Optional preview (disabled by default)
		if HEAD_N and HEAD_N > 0:
			try:
				table = pf.read_row_group(0) if pf.metadata and pf.metadata.num_row_groups > 0 else pf.read()
				if table.num_rows > HEAD_N:
					table = table.slice(0, HEAD_N)
				df = table.to_pandas()
				print()
				print(f"Head ({min(HEAD_N, len(df))} rows):")
				print(df.to_string(index=False))
			except Exception as e:
				print("Warning: failed to preview via pyarrow:", e, file=sys.stderr)


if __name__ == "__main__":
	main()