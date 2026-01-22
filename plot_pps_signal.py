import pandas as pd
import matplotlib.pyplot as plt
import os
import sys

# Define the path to the CSV file
#file_path = r"\\abtvdfs2.de.bosch.com\ismdfs\ilm\abt\IMS\Platform\30_Pretest\toyotaBEV3DataExtracting\20260109T112253\toyota_bev3_ohc_image_raw_1\sample_info.csv"
#file_path = r"\\abtvdfs2.de.bosch.com\ismdfs\ilm\abt\IMS\Platform\30_Pretest\toyotaBEV3DataExtracting\20260109T112253\toyota_bev3_a1_image_raw_1\sample_info.csv"
#file_path = r"\\abtvdfs2.de.bosch.com\ismdfs\ilm\abt\IMS\Platform\30_Pretest\toyotaBEV3DataExtracting\20260109T112253\toyota_bev3_a2_image_raw_1\sample_info.csv"
file_path = r"N:\Tie\20260113\Data\20260113T165229\toyota_bev3_a2_image_raw_1"
framegrabber_device_id = 2
def extract_pps_signal(filename):
    """
    Extracts the PPS signal value from the filename.
    The value is the 10-digit number from the 8th to 17th character.
    Example: "000000_1767954173923.png" -> 1767954173
    """
    try:
        # In Python, string slicing is 0-indexed, so we use [7:17]
        # to get characters from the 8th to the 17th position.
        pps_str = filename[7:17]
        return int(pps_str)
    except (ValueError, IndexError):
        # Return None if the filename is not in the expected format
        return None

try:
    # Resolve the input path: accept either a directory or a CSV file path
    input_path = sys.argv[1] if len(sys.argv) > 1 else file_path

    if os.path.isdir(input_path):
        csv_path = os.path.join(input_path, 'sample_info.csv')
    else:
        csv_path = input_path

    # Read the CSV file into a pandas DataFrame, using semicolon as a separator
    print(f"Reading CSV from: {csv_path}")
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"CSV not found at: {csv_path}")
    try:
        df = pd.read_csv(csv_path, sep=';')
    except PermissionError as pe:
        raise PermissionError(f"Permission denied reading CSV at: {csv_path}. If you provided a folder path, ensure you have read access or provide the full CSV path.") from pe

    # Check if the 'file_name' column exists
    if 'file_name' not in df.columns:
        print(f"Error: Column 'file_name' not found in the CSV file.")
    else:
        # Apply the function to the 'file_name' column to create a new 'pps_signal' column
        df['pps_signal'] = df['file_name'].apply(extract_pps_signal)

        # Drop rows where PPS signal could not be extracted
        df.dropna(subset=['pps_signal'], inplace=True)
        
        # Convert pps_signal to integer type
        df['pps_signal'] = df['pps_signal'].astype(int)

        # Define the target PPS values and the window size for plotting
        target_pps_values = [1768319813]
        window = 50  # Number of points to show before and after the target

        # Generate a plot for each target value
        for target_value in target_pps_values:
            # Find the index of the target value
            target_indices = df.index[df['pps_signal'] == target_value].tolist()

            if not target_indices:
                print(f"Warning: PPS value {target_value} not found in the data. Skipping plot.")
                continue

            # Use the first occurrence of the target value
            target_index = target_indices[0]

            # Define the start and end of the plotting window
            start_index = max(0, target_index - window)
            end_index = min(len(df), target_index + window + 1)

            # Select the data for the plot
            plot_data = df.iloc[start_index:end_index]

            # Create a new figure for the plot
            plt.figure(figsize=(15, 7))
            
            # Plot the PPS signal values in the window
            plt.plot(plot_data.index, plot_data['pps_signal'], marker='.', linestyle='-', label='PPS Signal')
            
            # Highlight the target point in red
            plt.plot(target_index, target_value, 'ro', markersize=10, label=f'Target: {target_value}')
            
            plt.title(f'FG {framegrabber_device_id} - PPS Signal Near Value {target_value}')
            plt.xlabel('Sample Index')
            plt.ylabel('PPS Signal Value')
            plt.legend()
            plt.grid(True)
            plt.show()

except FileNotFoundError:
    print(f"Error: The file was not found at the specified path: {file_path}")
except Exception as e:
    print(f"An error occurred: {e}")
