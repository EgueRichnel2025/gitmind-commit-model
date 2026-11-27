"""Resume and verify the pinned CommitChronicle source Parquet shards."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

REVISION = "5fd076e67b812a9f3d1999e5e40f71715f84bb51"
REPOSITORY = "JetBrains-Research/commit-chronicle"


def recover_one(
    item: dict[str, Any],
    *,
    cache_dir: Path,
    retries: int,
) -> dict[str, Any]:
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download

    relative_path = str(item["path"])
    errors: list[str] = []
    for attempt in range(1, retries + 1):
        try:
            local_path = Path(
                hf_hub_download(
                    repo_id=REPOSITORY,
                    filename=relative_path,
                    repo_type="dataset",
                    revision=REVISION,
                    cache_dir=str(cache_dir),
                )
            )
            size = local_path.stat().st_size
            if size != int(item["bytes"]):
                raise RuntimeError(f"Byte size mismatch: expected {item['bytes']}, got {size}")
            parquet = pq.ParquetFile(local_path)
            if parquet.metadata.num_rows != int(item["rows"]):
                raise RuntimeError(
                    f"Row mismatch: expected {item['rows']}, got {parquet.metadata.num_rows}"
                )
            if parquet.metadata.num_row_groups != int(item["row_groups"]):
                raise RuntimeError(
                    f"Row-group mismatch: expected {item['row_groups']}, "
                    f"got {parquet.metadata.num_row_groups}"
                )
            return {
                "path": relative_path,
                "status": "verified",
                "bytes": size,
                "rows": parquet.metadata.num_rows,
                "row_groups": parquet.metadata.num_row_groups,
                "attempts": attempt,
                "cache_path": str(local_path),
            }
        except Exception as error:  # noqa: BLE001
            errors.append(f"attempt {attempt}: {type(error).__name__}: {error}")
            if attempt < retries:
                time.sleep(min(attempt * 5, 30))
    return {
        "path": relative_path,
        "status": "failed",
        "attempts": retries,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--metadata-dir", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--retries", type=int, default=5)
    args = parser.parse_args()
    if args.workers < 1 or args.retries < 1:
        parser.error("workers and retries must be positive")

    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    all_items: list[dict[str, Any]] = []
    for split in ("train", "validation", "test"):
        metadata = json.loads(
            (args.metadata_dir / f"source_{split}_shard_metadata.json").read_text()
        )
        all_items.extend(metadata)

    report: dict[str, Any] = {
        "source": REPOSITORY,
        "revision": REVISION,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "expected_shards": len(all_items),
        "results": [],
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)

    # Executor.map retains metadata order while files download concurrently.
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(
                recover_one,
                item,
                cache_dir=args.cache_dir,
                retries=args.retries,
            )
            for item in all_items
        ]
        for index, future in enumerate(concurrent.futures.as_completed(futures), start=1):
            result = future.result()
            report["results"].append(result)
            print(
                f"[{index}/{len(all_items)}] {result['status']} "
                f"{result['path']} "
                f"({result.get('bytes', 0):,} bytes)",
                flush=True,
            )
            # Persist progress after every completed shard for restart safety.
            report["verified_shards"] = sum(
                row["status"] == "verified" for row in report["results"]
            )
            report["failed_shards"] = sum(row["status"] == "failed" for row in report["results"])
            temporary = args.report.with_suffix(args.report.suffix + ".tmp")
            temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            temporary.replace(args.report)

    report["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    report["results"] = sorted(report["results"], key=lambda row: row["path"])
    report["verified_shards"] = sum(row["status"] == "verified" for row in report["results"])
    report["failed_shards"] = sum(row["status"] == "failed" for row in report["results"])
    report["complete"] = report["failed_shards"] == 0
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(
        f"Recovery: {report['verified_shards']}/{report['expected_shards']} "
        f"verified; failed={report['failed_shards']}.",
        flush=True,
    )
    return 0 if report["complete"] else 2


if __name__ == "__main__":
    sys.exit(main())
