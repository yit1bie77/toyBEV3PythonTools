import pandas as pd
import matplotlib.pyplot as plt

# Define the path to the CSV file
# Using a raw string to handle backslashes in the path
## Master OHC
#file_path = r"\\abtvdfs2.de.bosch.com\ismdfs\ilm\abt\IMS\Platform\999_Transfer_deletedAll4Weeks\tmp\20260121T105642_omc-toybev3ohc-image-raw-1_svtav1crf35.csv"
## Slave a1
#file_path = r"\\abtvdfs2.de.bosch.com\ismdfs\ilm\abt\IMS\Platform\999_Transfer_deletedAll4Weeks\tmp\20260121T105642_omc-toybev3a1-image-raw-1_svtav1crf35.csv"
## Slave a2
file_path = r"\\abtvdfs2.de.bosch.com\ismdfs\ilm\abt\IMS\Platform\999_Transfer_deletedAll4Weeks\tmp\20260121T105642_omc-toybev3a2-image-raw-1_svtav1crf35.csv"

try:
    # Read the CSV file into a pandas DataFrame, using semicolon as a separator
    df = pd.read_csv(file_path, sep=';')

    # Check if the 'item_timestamp' column exists
    if 'sample_timestamp_ns' not in df.columns:
        print(f"Error: Column 'sample_timestamp_ns' not found in the CSV file.")
    else:
        # The 'item_timestamp' is treated as a numeric value (nanoseconds)
        # No conversion to datetime objects
        df['sample_timestamp_ns'] = pd.to_numeric(df['sample_timestamp_ns'])

        # Sort by timestamp to ensure correct order
        df = df.sort_values(by='sample_timestamp_ns').reset_index(drop=True)

        # Prepare raw timestamp values (scaled) for plotting
        # Convert nanoseconds to milliseconds: divide by 1_000_000
        ts_scaled = df['sample_timestamp_ns'] / 1_000_000

        # Define the number of points to plot. Change this value as needed.
        points_to_plot = 900

        # Plotting the timestamps for the first N points
        plt.figure(figsize=(15, 7))

        # Take the first N points for plotting
        plot_ts = ts_scaled.head(points_to_plot)

        # Plot the first N timestamps as discrete points
        plt.plot(plot_ts.index, plot_ts, 'b.', label='Timestamp (scaled)')

        plt.title(f'First {points_to_plot} values of sample_timestamp_ns (ms)')
        plt.xlabel('Sample Index')
        plt.ylabel('Timestamp (ms)')
        plt.legend()
        plt.grid(True)
        plt.show()

        # --- Plot consecutive timestamp differences with tolerance check ---
        # Calculate differences between consecutive timestamps and convert to milliseconds (ns -> ms)
        time_diffs = df['sample_timestamp_ns'].diff() / 1_000_000

        # Tolerance bounds fixed at 39.5 ms - 40.5 ms
        expected_diff = 33.3
        lower_bound = expected_diff * 0.99
        upper_bound = expected_diff * 1.01

        # Identify out-of-tolerance points
        error_indices = []
        error_diffs = []
        for i in range(1, len(time_diffs)):
            diff = time_diffs[i]
            if not (lower_bound < diff < upper_bound):
                error_indices.append(i)
                error_diffs.append(diff)

        # Plot only the first N differences
        plt.figure(figsize=(15, 7))
        plot_time_diffs = time_diffs.head(points_to_plot)
        plt.plot(plot_time_diffs.index, plot_time_diffs, 'b.', label='Timestamp Difference (ms)')

        # Highlight out-of-tolerance points within first N
        plot_error_indices = [i for i in error_indices if i < points_to_plot]
        plot_error_diffs = [diff for i, diff in zip(error_indices, error_diffs) if i < points_to_plot]
        if plot_error_indices:
            plt.plot(plot_error_indices, plot_error_diffs, 'rx', label='Outside 40ms ±5%')

        # Add tolerance lines
        plt.axhline(y=lower_bound, color='r', linestyle='--', label=f'Lower Bound ({lower_bound:.2f} ms)')
        plt.axhline(y=upper_bound, color='r', linestyle='--', label=f'Upper Bound ({upper_bound:.2f} ms)')

        plt.title(f'First {points_to_plot} consecutive timestamp differences (ms)')
        plt.xlabel('Sample Index')
        plt.ylabel('Difference (ms)')
        plt.legend()
        plt.grid(True)
        plt.show()

except FileNotFoundError:
    print(f"Error: The file was not found at the specified path: {file_path}")
except Exception as e:
    print(f"An error occurred: {e}")
