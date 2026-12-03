#!/usr/bin/env python3
"""
Simple XRF Spectrum Parser for Extracted Hex Files
Converts hex format to readable CSV and creates plots.
Handles both single multi-beam (concatenated) files and sets of single-beam files.
"""

import numpy as np
import matplotlib.pyplot as plt
from scipy.signal import find_peaks, savgol_filter
import struct
import pandas as pd
from pathlib import Path
import sys
import argparse
import re
import sqlite3

# Elements to ignore in percentage calculations (instrument artifacts)
IGNORED_ELEMENTS = ['Rh', 'Ar', 'Pd', 'Ag', 'Cd', 'Sn', 'Sb', 'W']

# Approximate sensitivity factors to correct for detector efficiency
SENSITIVITY_FACTORS = {
    'Mg': 50.0, 'Al': 30.0, 'Si': 15.0, 'P': 8.0, 'S': 5.0, 
    'Cl': 3.0, 'K': 1.5, 'Ca': 1.2, 'Ti': 1.1, 'Mn': 1.0, 'Fe': 1.0
}

def parse_hex_file(filepath):
    """Parse hex format spectrum file"""
    with open(filepath, 'r') as f:
        hex_data = f.read()
    
    # Find the start of the hex data (handles optional '0x' prefix)
    start_index = hex_data.find('0x')
    if start_index != -1:
        hex_data = hex_data[start_index+2:]
    
    # Clean hex string
    hex_data = hex_data.strip().replace(' ', '').replace('\n', '')
    
    counts = []
    # Parse as 32-bit integers (8 hex chars = 4 bytes)
    for i in range(0, len(hex_data) - 7, 8):
        hex_chunk = hex_data[i:i+8]
        try:
            # Little-endian format
            bytes_data = bytes.fromhex(hex_chunk)
            value = struct.unpack('<I', bytes_data)[0]
            counts.append(value)
        except Exception as e:
            # print(f"Warning: Skipping invalid hex chunk '{hex_chunk}': {e}")
            counts.append(0)
    
    return np.array(counts)

def identify_peaks(spectrum, energy_per_channel=0.02, height_threshold=0.02, tolerance=0.2):
    """Find and identify peaks in spectrum"""
    
    # Element energies (keV)
    elements = {
        'Mg': 1.254, 'Al': 1.487, 'Si': 1.740, 'P': 2.013, 'S': 2.308, 
        'Cl': 2.622, 'K': 3.314, 'Ca': 3.692, 'Sc': 4.091, 'Ti': 4.511, 
        'V': 4.952, 'Cr': 5.415, 'Mn': 5.899, 'Fe': 6.404, 'Co': 6.930, 
        'Ni': 7.478, 'Cu': 8.048, 'Zn': 8.639, 'Ga': 9.251, 'Ge': 9.886, 
        'As': 10.543, 'Se': 11.222, 'Br': 11.924, 'Rb': 13.395, 'Sr': 14.165, 
        'Y': 14.958, 'Zr': 15.775, 'Nb': 16.615, 'Mo': 17.479, 'Pd': 21.177, 
        'Ag': 22.163, 'Cd': 23.174, 'Sn': 25.271, 'Sb': 26.359,
        'W': 8.398, 'Au': 9.713, 'Hg': 9.989, 'Pb': 10.551, 'Bi': 10.839, 
        'Th': 12.967, 'U': 13.615
    }
    
    # Smooth spectrum
    if len(spectrum) > 11:
        smoothed = savgol_filter(spectrum, 11, 3)
    else:
        smoothed = spectrum
    
    # Find peaks
    max_counts = np.max(smoothed)
    if max_counts == 0: # Avoid division by zero on empty spectra
        return []
        
    peaks, properties = find_peaks(smoothed, 
                                  height=max_counts * height_threshold,
                                  distance=5)
    
    peak_list = []
    for i, peak_idx in enumerate(peaks):
        energy = peak_idx * energy_per_channel
        
        # Find closest element
        element = None
        min_diff = tolerance  # keV tolerance

        # Special handling for Rh L-line artifact
        if 2.68 <= energy <= 2.75:
            element = 'Rh'
        else:
            for elem, elem_energy in elements.items():
                # Special handling for Cl
                if elem == 'Cl' and not (2.60 <= energy <= 2.64):
                    continue
                
                if abs(energy - elem_energy) < min_diff:
                    min_diff = abs(energy - elem_energy)
                    element = elem
        
        peak_list.append({
            'channel': peak_idx,
            'energy_keV': round(energy, 3),
            'counts': int(spectrum[peak_idx]),
            'element': element
        })

    # Add sensitivity, weighted counts, and corrected percentage
    for p in peak_list:
        sensitivity = SENSITIVITY_FACTORS.get(p['element'], 1.0)
        p['weighted_counts'] = p['counts'] * sensitivity
        p['is_ignored'] = p['element'] in IGNORED_ELEMENTS

    # Sum weighted counts for valid (non-ignored) elements
    valid_weighted_sum = sum(p['weighted_counts'] for p in peak_list if p['element'] and not p['is_ignored'])

    # Calculate corrected percentage for each peak
    if valid_weighted_sum > 0:
        for p in peak_list:
            p['corrected_percentage'] = (p['weighted_counts'] / valid_weighted_sum) * 100 if p['element'] and not p['is_ignored'] else 0.0
    else:
        for p in peak_list:
            p['corrected_percentage'] = 0.0
    
    return sorted(peak_list, key=lambda x: x['counts'], reverse=True)

def create_plot(spectrum, peaks, filename, energy_range=40.0):
    """Create individual spectrum plot"""
    channels = len(spectrum)
    energies = np.arange(channels) * (energy_range / channels)
    max_c = np.max(spectrum)
    
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10))
    fig.suptitle(f'XRF Spectrum - {filename}', fontsize=16)
    
    # Linear plot
    ax1.plot(energies, spectrum, 'b-', linewidth=0.5)
    ax1.set_xlabel('Energy (keV)')
    ax1.set_ylabel('Counts')
    ax1.set_title('Linear Scale')
    ax1.grid(True, alpha=0.3)
    ax1.set_xlim(0, energy_range)
    
    # Annotate major peaks
    for peak in peaks[:8]:
        if peak['element']:
            ax1.annotate(f"{peak['element']}\n{peak['energy_keV']:.1f}",
                        xy=(peak['energy_keV'], peak['counts']),
                        xytext=(peak['energy_keV'], peak['counts'] + max_c * 0.05),
                        ha='center', fontsize=8,
                        arrowprops=dict(arrowstyle='->', lw=0.5))
    
    # Log plot
    spectrum_log = spectrum.copy()
    spectrum_log[spectrum_log <= 0] = 0.1
    ax2.semilogy(energies, spectrum_log, 'r-', linewidth=0.5)
    ax2.set_xlabel('Energy (keV)')
    ax2.set_ylabel('Counts (log)')
    ax2.set_title('Log Scale')
    ax2.grid(True, alpha=0.3)
    ax2.set_xlim(0, energy_range)
    
    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    return fig

def create_combined_plot(spectra, all_peaks_lists, filename, energy_range=40.0, beam_numbers=None):
    """Create a combined plot for all beams."""
    num_beams = len(spectra)
    if num_beams == 0:
        return None

    if beam_numbers is None:
        beam_numbers = range(1, num_beams + 1)
    
    # 2 rows (lin, log) and num_beams columns
    fig, axes = plt.subplots(2, num_beams, figsize=(7 * num_beams, 10), squeeze=False)
    
    for i, spectrum in enumerate(spectra):
        beam_num = beam_numbers[i]
        peaks = all_peaks_lists[i]
        channels = len(spectrum)
        energies = np.arange(channels) * (energy_range / channels)
        max_c = np.max(spectrum)
        
        # --- Linear plot (Row 0) ---
        ax_lin = axes[0, i]
        ax_lin.plot(energies, spectrum, 'b-', linewidth=0.5)
        ax_lin.set_xlabel('Energy (keV)')
        if i == 0:
            ax_lin.set_ylabel('Counts')
        ax_lin.set_title(f'Beam {beam_num} - Linear')
        ax_lin.grid(True, alpha=0.3)
        ax_lin.set_xlim(0, energy_range)
        
        # Annotate
        for peak in peaks[:5]: # Top 5
            if peak['element']:
                ax_lin.annotate(f"{peak['element']}",
                                xy=(peak['energy_keV'], peak['counts']),
                                xytext=(peak['energy_keV'], peak['counts'] + max_c*0.05),
                                ha='center', fontsize=8,
                                arrowprops=dict(arrowstyle='->', lw=0.5))

        # --- Log plot (Row 1) ---
        ax_log = axes[1, i]
        spectrum_log = spectrum.copy()
        spectrum_log[spectrum_log <= 0] = 0.1
        ax_log.semilogy(energies, spectrum_log, 'r-', linewidth=0.5)
        ax_log.set_xlabel('Energy (keV)')
        if i == 0:
            ax_log.set_ylabel('Counts (log)')
        ax_log.set_title(f'Beam {beam_num} - Log')
        ax_log.grid(True, alpha=0.3)
        ax_log.set_xlim(0, energy_range)
    
    fig.suptitle(f'XRF Spectrum (All Beams) - {filename}', fontsize=16)
    plt.tight_layout(rect=[0, 0.03, 1, 0.95]) # Adjust for suptitle
    return fig

def get_vanta_data(db_path, test_id):
    """Query Vanta SQLite database for a full report for a given test ID."""
    try:
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        cursor = con.cursor()

        # 1. Fetch Metadata
        meta_query = """
            SELECT
                ar.testDateTime,
                ar.methodDispName,
                ar.testType
            FROM analysisresult ar
            WHERE ar.testId = ?
        """
        cursor.execute(meta_query, (test_id,))
        meta_result = cursor.fetchone()
        if not meta_result:
            print(f"No analysisresult found for Test ID: {test_id}")
            con.close()
            return None, None
        
        metadata = dict(meta_result)

        # Fetch testinfo and find Duration
        info_query = "SELECT label, info FROM testinfo WHERE testId = ?"
        cursor.execute(info_query, (test_id,))
        test_info_rows = cursor.fetchall()
        info_dict = {row['label']: row['info'] for row in test_info_rows}
        metadata['Duration'] = info_dict.get('Duration', 'N/A')

        # 2. Fetch Location
        loc_query = "SELECT latitude, longitude, elevation FROM location WHERE testId = ?"
        cursor.execute(loc_query, (test_id,))
        loc_result = cursor.fetchone()
        if loc_result:
            metadata.update(dict(loc_result))
        else:
            metadata.update({'latitude': None, 'longitude': None, 'elevation': None})

        # 3. Fetch Composition Data
        composition_query = """
            SELECT
                er.elementName,
                er.concentration,
                er.error,
                cr.compoundName
            FROM elementresult er
            LEFT JOIN compoundresult cr ON er.testId = cr.testId AND er.elementName = cr.elementName
            WHERE er.testId = ?
            ORDER BY er.concentration DESC
        """
        cursor.execute(composition_query, (test_id,))
        composition_results = cursor.fetchall()
        
        con.close()

        composition_data = [dict(row) for row in composition_results]

        return metadata, composition_data

    except Exception as e:
        print(f"Database error: {e}")
        return None, None

def export_csv(spectrum, peaks, output_base, energy_range=40.0):
    """Export spectrum and peaks to CSV"""
    channels = len(spectrum)
    energies = np.arange(channels) * (energy_range / channels)
    
    # Full spectrum
    df_spectrum = pd.DataFrame({
        'Channel': np.arange(channels),
        'Energy_keV': energies,
        'Counts': spectrum
    })
    spec_file = f'{output_base}_spectrum.csv'
    df_spectrum.to_csv(spec_file, index=False)
    
    # Peaks
    peak_file = None
    if peaks:
        df_peaks = pd.DataFrame(peaks)
        peak_file = f'{output_base}_peaks.csv'
        df_peaks.to_csv(peak_file, index=False)
    
    if peak_file:
        print(f"  Saved: {spec_file} and {peak_file}")
    else:
        print(f"  Saved: {spec_file}")

def process_files(args, output_dir):
    """Process XRF hex file(s), handling single-file multi-beam or multi-file single-beam."""
    
    input_path = Path(args.input_file)
    
    file_stem = input_path.stem
    match = re.match(r'^(.*)-([1-3])$', file_stem)

    spectra = []
    base_name = ""
    beam_numbers = []

    if match:
        # Multi-file mode
        base_name = match.group(1)
        print(f"\nDetected multi-file set with base: {base_name}")
        
        input_files_map = {}
        for i in range(1, 4):
            potential_file = input_path.with_name(f"{base_name}-{i}{input_path.suffix}")
            if potential_file.exists():
                input_files_map[i] = potential_file
        
        beam_numbers = sorted(input_files_map.keys())
        input_files = [input_files_map[i] for i in beam_numbers]

        print(f"  Found {len(input_files)} files to process:")
        for f in input_files:
            print(f"    - {f.name}")

        for f in input_files:
            spectra.append(parse_hex_file(f))
    else:
        # Single-file (concatenated) mode
        print(f"\nProcessing as single file: {args.input_file}")
        all_counts = parse_hex_file(args.input_file)
        
        channels_per_spectrum = args.channels
        num_beams = len(all_counts) // channels_per_spectrum
        
        if len(all_counts) % channels_per_spectrum != 0 or num_beams == 0:
            print(f"Error: File size ({len(all_counts)} channels) is not a clean multiple of {channels_per_spectrum} channels.")
            print("Please check the --channels parameter.")
            return

        print(f"  Total channels found: {len(all_counts)}")
        print(f"  Detected Beams: {num_beams} (at {channels_per_spectrum} channels/beam)")

        spectra = np.split(all_counts, num_beams)
        base_name = input_path.stem
        beam_numbers = list(range(1, num_beams + 1))

    all_spectra_list = spectra
    all_peaks_list_of_lists = []
    all_peaks_flat_list = []
    
    for i, spectrum in enumerate(spectra):
        beam_num = beam_numbers[i]
        print(f"\n--- Processing Beam {beam_num} ---")
        
        print(f"  Total counts: {np.sum(spectrum):,}")
        print(f"  Max counts: {np.max(spectrum):,}")
        
        # Find peaks
        energy_per_channel = args.energy_range / len(spectrum)
        peaks = identify_peaks(spectrum, energy_per_channel, args.peak_height, args.tolerance)
        all_peaks_list_of_lists.append(peaks)
        print(f"  Peaks found: {len(peaks)}")
        
        # Elements
        elements = [p['element'] for p in peaks if p['element']]
        unique_elements = list(dict.fromkeys(elements))
        if unique_elements:
            print(f"  Elements: {', '.join(unique_elements[:10])}")
        
        # --- Create individual outputs ---
        output_base = str(output_dir / f"{base_name}_beam{beam_num}")
        
        # Plot
        if args.save_individual_plots:
            fig = create_plot(spectrum, peaks, f"{base_name} - Beam {beam_num}", args.energy_range)
            plot_filename = f'{output_base}_plot.png'
            fig.savefig(plot_filename, dpi=150, bbox_inches='tight')
            print(f"  Saved: {plot_filename}")
            plt.close(fig)
        
        # CSV
        if args.save_csv:
            export_csv(spectrum, peaks, output_base, args.energy_range)
        
        # Summary
        print("\n  Top 5 peaks:")
        for peak in peaks[:5]:
            elem = f"[{peak['element']}]" if peak['element'] else ""
            percentage_str = f"({peak.get('corrected_percentage', 0):.2f}%)"
            print(f"    {peak['energy_keV']:6.2f} keV: {peak['counts']:8,} counts {percentage_str: >8} {elem}")
        
        # Add beam info for combined CSV
        peaks_with_beam_info = [dict(p, beam=beam_num) for p in peaks]
        all_peaks_flat_list.extend(peaks_with_beam_info)

    # --- Create Combined Outputs ---
    print("\n--- Summary ---")
    
    # Combined Plot
    if args.save_combined_plot:
        fig_comb = create_combined_plot(all_spectra_list, all_peaks_list_of_lists, base_name, args.energy_range, beam_numbers=beam_numbers)
        if fig_comb:
            comb_plot_file = output_dir / f"{base_name}_combined_plot.png"
            fig_comb.savefig(comb_plot_file, dpi=150, bbox_inches='tight')
            print(f"Saved combined plot: {comb_plot_file}")
            plt.close(fig_comb)

    # Combined Peaks CSV
    if args.save_csv and all_peaks_flat_list:
        df_all_peaks = pd.DataFrame(all_peaks_flat_list)
        # Reorder columns for clarity
        cols = ['beam', 'channel', 'energy_keV', 'counts', 'weighted_counts', 'corrected_percentage', 'element', 'is_ignored']
        df_all_peaks = df_all_peaks[[c for c in cols if c in df_all_peaks]]
        
        combined_peaks_file = output_dir / f"{base_name}_all_peaks.csv"
        df_all_peaks.to_csv(combined_peaks_file, index=False, float_format='%.4f')
        print(f"Saved combined peaks: {combined_peaks_file}")

        # --- Element Percentage Calculation ---
        # Filter for peaks that are identified and not ignored
        element_peaks = df_all_peaks[df_all_peaks['element'].notna() & (df_all_peaks['is_ignored'] == False)].copy()
        
        if not element_peaks.empty:
            # Sum weighted counts for each element across all beams
            element_summary = element_peaks.groupby('element')['weighted_counts'].sum().reset_index()
            total_valid_weighted_counts = element_summary['weighted_counts'].sum()
            
            if total_valid_weighted_counts > 0:
                element_summary['percentage'] = (element_summary['weighted_counts'] / total_valid_weighted_counts) * 100
                element_summary = element_summary.sort_values(by='percentage', ascending=False)
                
                percentage_file = output_dir / f"{base_name}_element_percentages.csv"
                element_summary.to_csv(percentage_file, index=False, float_format='%.4f')
                print(f"Saved element percentages: {percentage_file}")
    
    print("\nDone.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Parse Vanta XRF hex spectrum files or query Vanta database. Detects and combines multi-file sets (e.g., file-1.spec, file-2.spec) or processes single concatenated files.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    parser.add_argument(
        "input_file",
        nargs='?',
        default=None,
        help="Path to the input hex spectrum file (.spec or .txt). If part of a set (e.g., 'file-1.spec'), others will be auto-detected."
    )
    parser.add_argument(
        "--db",
        help="Path to the Vanta SQLite database file."
    )
    parser.add_argument(
        "--id",
        type=int,
        help="Test ID to query from the database."
    )
    parser.add_argument(
        "-o", "--output-dir",
        default=".",
        help="Directory to save output files."
    )
    parser.add_argument(
        "-c", "--channels",
        type=int, 
        default=2048, 
        help="Number of channels per spectrum (beam)"
    )
    parser.add_argument(
        "-e", "--energy-range", 
        type=float, 
        default=40.96, 
        help="Max energy range in keV for the spectrum"
    )
    parser.add_argument(
        "-t", "--tolerance", 
        type=float, 
        default=0.2, 
        help="Energy tolerance (keV) for identifying elements"
    )
    parser.add_argument(
        "-p", "--peak-height", 
        type=float, 
        default=0.02, 
        help="Peak height threshold as a fraction of max counts (0.0 to 1.0)"
    )
    parser.add_argument(
        "--no-individual-plots",
        action="store_false",
        dest="save_individual_plots",
        help="Do not save individual plots for each beam"
    )
    parser.add_argument(
        "--no-combined-plot",
        action="store_false",
        dest="save_combined_plot",
        help="Do not save the combined plot for all beams"
    )
    parser.add_argument(
        "--no-csv",
        action="store_false",
        dest="save_csv",
        help="Do not save any CSV files"
    )
    parser.set_defaults(save_individual_plots=True, save_combined_plot=True, save_csv=True)

    args = parser.parse_args()

    # Create output directory if it doesn't exist
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # --- Database Querying ---
    if args.db and args.id:
        if not Path(args.db).exists():
            print(f"Database file not found: {args.db}")
            sys.exit(1)
            
        print(f"\n--- Querying Database for Test ID: {args.id} ---")
        metadata, composition_data = get_vanta_data(args.db, args.id)
        
        if metadata and composition_data is not None:
            # --- Print Summary ---
            print(f"Processed Test ID: {args.id} | Method: {metadata['methodDispName']} | Date: {metadata['testDateTime']}")

            # --- Process and Save Metadata ---
            meta_df = pd.DataFrame({
                'TestID': [args.id],
                'Timestamp': [metadata['testDateTime']],
                'Method': [metadata['methodDispName']],
                'Mode': [metadata['testType']],
                'Duration': [metadata['Duration']],
                'Latitude': [metadata.get('latitude')],
                'Longitude': [metadata.get('longitude')],
                'Altitude': [metadata.get('elevation')]
            })
            meta_output_file = output_dir / f"vanta_metadata_{args.id}.csv"
            meta_df.to_csv(meta_output_file, index=False)
            print(f"\nSaved metadata to: {meta_output_file}")

            # --- Process and Save Composition Data ---
            composition_list = []
            for row in composition_data:
                if row['compoundName']:
                    analyte = row['compoundName']
                    analyte_type = 'Compound'
                else:
                    analyte = row['elementName']
                    analyte_type = 'Element'
                composition_list.append({
                    'Analyte': analyte,
                    'Concentration': row['concentration'],
                    'Error': row['error'],
                    'Type': analyte_type
                })
            
            comp_df = pd.DataFrame(composition_list)
            
            # Ensure columns are in the desired order
            if not comp_df.empty:
                comp_df = comp_df[['Analyte', 'Concentration', 'Error', 'Type']]

            data_output_file = output_dir / f"vanta_data_{args.id}.csv"
            comp_df.to_csv(data_output_file, index=False, float_format='%.4f')
            print(f"Saved composition data to: {data_output_file}")

            # --- Print Top 5 Analytes ---
            print("\nTop 5 Analytes by Concentration:")
            print(comp_df.head(5).to_string(index=False))

    # --- Spectrum File Processing ---
    if args.input_file:
        if not Path(args.input_file).exists():
            print(f"Spectrum file not found: {args.input_file}")
            sys.exit(1)
        
        process_files(args, output_dir)
    
    if not args.db and not args.input_file:
        print("Error: You must provide an input file or both --db and --id.")
        parser.print_help()
        sys.exit(1)
