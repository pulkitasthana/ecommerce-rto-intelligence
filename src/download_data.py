"""Download the Oowia 2025 India Order Dataset from Hugging Face Hub."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download

REPO_ID = "gnomedster/oowia-print-on-demand-india-order-dataset"
FILENAME = "data.csv"
REPO_TYPE = "dataset"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "raw" / "oowia_2025_orders.csv"


def download_dataset(output_path: Path = DEFAULT_OUTPUT_PATH, force: bool = False) -> Path:
    """Download `data.csv` from Hugging Face Hub into `output_path`."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_path.exists() and output_path.stat().st_size > 0 and not force:
        size_mb = output_path.stat().st_size / (1024 * 1024)
        print(f"Dataset already exists at {output_path} ({size_mb:.2f} MB). Use --force to re-download.")
        return output_path

    print(f"Downloading {FILENAME} from {REPO_ID} (repo_type={REPO_TYPE})...")
    cached_path = Path(
        hf_hub_download(
            repo_id=REPO_ID,
            filename=FILENAME,
            repo_type=REPO_TYPE,
            force_download=force,
        )
    )

    shutil.copy2(cached_path, output_path)
    size_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"Saved dataset to {output_path} ({size_mb:.2f} MB).")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Oowia 2025 India Order Dataset.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Destination path for the raw CSV file.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download and overwrite the existing raw CSV file.",
    )
    args = parser.parse_args()
    download_dataset(output_path=args.output, force=args.force)


if __name__ == "__main__":
    main()
