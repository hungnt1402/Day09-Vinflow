"""Input Reader module for loading and validating dispute cases."""

import json
import re
import zipfile
from pathlib import Path
from typing import List, Union

from vinflow.domain.case import CaseInput

CASE_FILENAME_PATTERN = re.compile(r"^EC_\d{3}\.json$")


class InputReader:
    """Reads and validates dispute cases from directory or zip archive."""

    @staticmethod
    def read_inputs(source_path: Union[str, Path]) -> List[CaseInput]:
        """Read cases from a directory or zip file.
        
        Args:
            source_path: Path to directory or input.zip archive.
            
        Returns:
            List of validated CaseInput objects sorted by case_id.
            
        Raises:
            ValueError: If validation fails or invalid files are encountered.
            FileNotFoundError: If source_path does not exist.
        """
        path = Path(source_path)
        if not path.exists():
            raise FileNotFoundError(f"Input source path does not exist: {path}")

        if path.is_file() and path.suffix.lower() == ".zip":
            return InputReader._read_from_zip(path)
        elif path.is_dir():
            return InputReader._read_from_dir(path)
        else:
            raise ValueError(f"Invalid input source: {path}. Must be a directory or .zip file.")

    @staticmethod
    def _read_from_zip(zip_path: Path) -> List[CaseInput]:
        cases: List[CaseInput] = []
        seen_case_ids = set()

        with zipfile.ZipFile(zip_path, "r") as zf:
            for entry_name in zf.namelist():
                # Ignore directory entries
                if entry_name.endswith("/"):
                    continue

                # Strip acceptable prefix 'input/' if present
                clean_name = entry_name
                if clean_name.startswith("input/"):
                    clean_name = clean_name[len("input/"):]

                # Ignore known .gitkeep
                if clean_name == ".gitkeep":
                    continue

                # Validate safety and filename pattern
                if "/" in clean_name or "\\" in clean_name or ".." in clean_name:
                    raise ValueError(f"Invalid nested or path traversal entry in zip: {entry_name}")

                if not CASE_FILENAME_PATTERN.match(clean_name):
                    raise ValueError(f"Unexpected file in zip input archive: {entry_name}")

                expected_case_id = clean_name[:-5]  # Strip .json
                if expected_case_id in seen_case_ids:
                    raise ValueError(f"Duplicate case_id in zip: {expected_case_id}")

                # Read and parse JSON content in memory
                with zf.open(entry_name) as f:
                    raw_data = json.load(f)

                case_input = InputReader._validate_and_parse(raw_data, expected_case_id, entry_name)
                seen_case_ids.add(case_input.case_id)
                cases.append(case_input)

        cases.sort(key=lambda c: c.case_id)
        return cases

    @staticmethod
    def _read_from_dir(dir_path: Path) -> List[CaseInput]:
        cases: List[CaseInput] = []
        seen_case_ids = set()

        for file_path in dir_path.iterdir():
            if file_path.is_dir():
                continue

            filename = file_path.name
            if filename == ".gitkeep":
                continue

            if not CASE_FILENAME_PATTERN.match(filename):
                raise ValueError(f"Unexpected file in input directory: {filename}")

            expected_case_id = filename[:-5]
            if expected_case_id in seen_case_ids:
                raise ValueError(f"Duplicate case_id in directory: {expected_case_id}")

            with open(file_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)

            case_input = InputReader._validate_and_parse(raw_data, expected_case_id, filename)
            seen_case_ids.add(case_input.case_id)
            cases.append(case_input)

        cases.sort(key=lambda c: c.case_id)
        return cases

    @staticmethod
    def _validate_and_parse(raw_data: dict, expected_case_id: str, file_ref: str) -> CaseInput:
        """Validate case fields and parse into CaseInput model."""
        case_id = raw_data.get("case_id")
        if case_id != expected_case_id:
            raise ValueError(f"Case ID mismatch in {file_ref}: expected {expected_case_id}, got {case_id}")

        req = raw_data.get("customer_request", {})
        claimed_order_id = req.get("claimed_order_id")
        if not claimed_order_id or not isinstance(claimed_order_id, str) or not claimed_order_id.strip():
            raise ValueError(f"Missing or invalid claimed_order_id in {file_ref}")

        policy_version = raw_data.get("policy_version")
        if policy_version != "EC_POLICY_V2":
            raise ValueError(f"Invalid policy_version in {file_ref}: {policy_version}")

        return CaseInput.model_validate(raw_data)
