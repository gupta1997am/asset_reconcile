import csv
import os
import re
from collections import defaultdict

# Custom Exceptions
class InvalidHeaderException(Exception):
    pass

class InvalidAssetCodeException(Exception):
    pass


# Asset Class
class Asset:
    def __init__(self, asset_code, day_no, asset_type, filename, owner_email, tags):
        self.asset_code = asset_code
        self.day_no = int(day_no)
        self.asset_type = asset_type
        self.filename = filename
        self.owner_email = owner_email
        self.tags = tags


# Reconciliation Class
class AssetReconciler:
    EXPECTED_HEADERS = ['asset_code', 'day_no', 'asset_type', 'filename', 'owner_email', 'tags']
    VALID_TYPES = {'image', 'video', 'css', 'js', 'csv'}

    def __init__(self, manifest_path, assets_folder):
        self.manifest_path = manifest_path
        self.assets_folder = assets_folder

        self.assets = []
        self.valid_assets = []

        self.duplicates = []
        self.missing_files = []
        self.orphan_files = []
        self.warnings = []
        self.invalid_rows = []  # Now stores tuples: (row_index, error_message)

    # Header Validation
    def validate_headers(self, headers):
        if headers != self.EXPECTED_HEADERS:
            raise InvalidHeaderException(f"Invalid CSV Headers. Expected: {self.EXPECTED_HEADERS}, Got: {headers}")

    # Asset Code Validation
    def validate_asset_code(self, code):
        pattern = r'^A-\d{3}$'
        if not re.match(pattern, code):
            raise InvalidAssetCodeException(f"Invalid Asset Code format: {code}")

    # Email Validation
    def validate_email(self, email):
        pattern = r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'
        return bool(re.match(pattern, email))

    # Clean and split tags safely without recursion
    def clean_tags(self, tags_string):
        if not tags_string:
            return []
        return [tag.strip() for tag in tags_string.split('|') if tag.strip()]

    # Read Manifest
    def load_manifest(self):
        if not os.path.exists(self.manifest_path):
            print(f"Error: Manifest file '{self.manifest_path}' not found.")
            return

        with open(self.manifest_path, 'r', newline='', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            self.validate_headers(reader.fieldnames)

            for idx, row in enumerate(reader, start=2):  # start=2 accounts for 1-based index + header row
                try:
                    self.validate_asset_code(row['asset_code'])
                    
                    if not self.validate_email(row['owner_email']):
                        raise ValueError(f"Invalid Email Address: {row['owner_email']}")
                    
                    day = int(row['day_no'])
                    if not (1 <= day <= 40):
                        raise ValueError(f"Day {day} outside valid range (1-40)")

                    if day > 30:
                        self.warnings.append(f"Row {idx}: {row['asset_code']} references Day {day} (Post-30 Day Warning)")

                    if row['asset_type'] not in self.VALID_TYPES:
                        raise ValueError(f"Invalid Asset Type: {row['asset_type']}")

                    tags = self.clean_tags(row['tags'])
                    
                    asset = Asset(
                        row['asset_code'],
                        row['day_no'],
                        row['asset_type'],
                        row['filename'],
                        row['owner_email'],
                        tags
                    )
                    self.assets.append(asset)
                except Exception as e:
                    self.invalid_rows.append((idx, str(e)))

    # Duplicate Detection & Filtering
    def detect_duplicates(self):
        seen_codes = set()
        seen_filenames = set()
        unique_assets = []

        for asset in self.assets:
            is_duplicate = False
            
            if asset.asset_code in seen_codes:
                self.duplicates.append(f"Duplicate Code: {asset.asset_code}")
                is_duplicate = True
            else:
                seen_codes.add(asset.asset_code)

            if asset.filename in seen_filenames:
                self.duplicates.append(f"Conflicting Filename: {asset.filename}")
                is_duplicate = True
            else:
                seen_filenames.add(asset.filename)

            # Only keep the asset if it wasn't a duplicate code or filename
            if not is_duplicate:
                unique_assets.append(asset)
                
        self.assets = unique_assets

    # Compare Files
    def compare_files(self):
        manifest_files = {asset.filename for asset in self.assets}
        
        # Guard clause if assets folder doesn't exist
        if not os.path.exists(self.assets_folder):
            print(f"Warning: Assets folder '{self.assets_folder}' not found. Treating all files as missing.")
            actual_files = set()
        else:
            actual_files = set(os.listdir(self.assets_folder))

        self.missing_files = list(manifest_files - actual_files)
        self.orphan_files = list(actual_files - manifest_files)

        for asset in self.assets:
            if asset.filename not in self.missing_files:
                self.valid_assets.append(asset)

    # Nested Dictionary Grouping
    def group_assets(self):
        grouped = defaultdict(lambda: defaultdict(list))
        for asset in self.valid_assets:
            grouped[asset.day_no][asset.asset_type].append(asset.filename)
        return grouped

    # Sort Assets
    def sort_assets(self):
        self.valid_assets = sorted(self.valid_assets, key=lambda x: x.day_no)

    # Deployment CSV Generation
    def generate_manifest(self):
        with open('deployment_ready_manifest.csv', 'w', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            writer.writerow(self.EXPECTED_HEADERS)

            for asset in self.valid_assets:
                writer.writerow([
                    asset.asset_code,
                    asset.day_no,
                    asset.asset_type,
                    asset.filename,
                    asset.owner_email,
                    "|".join(asset.tags)
                ])

    # Enhanced Report Generation
    def generate_report(self):
        with open('reconciliation_report.txt', 'w', encoding='utf-8') as file:
            sections = [
                ("INVALID ROWS (SKIPPED)", [f"Row {idx}: {msg}" for idx, msg in self.invalid_rows]),
                ("DUPLICATES", self.duplicates),
                ("MISSING FILES", self.missing_files),
                ("ORPHAN FILES", self.orphan_files),
                ("WARNINGS", self.warnings)
            ]

            for title, items in sections:
                file.write(f"{title}\n")
                file.write("-" * len(title) + "\n")
                if items:
                    for item in items:
                        file.write(f"{item}\n")
                else:
                    file.write("None\n")
                file.write("\n")

            file.write(f"Valid Assets Compiled: {len(self.valid_assets)}\n")

    # Run All
    def execute(self):
        self.load_manifest()
        self.detect_duplicates()
        self.compare_files()
        self.sort_assets()
        self.group_assets()
        self.generate_manifest()
        self.generate_report()
        print("Reconciliation Completed Successfully.")


if __name__ == "__main__":
    reconciler = AssetReconciler("assets_manifest.csv", "assets")
    reconciler.execute()