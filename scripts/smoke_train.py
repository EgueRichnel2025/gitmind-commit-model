import argparse
import tempfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from gitmind_commit_model.data.dataset_builder import EXAMPLE_SCHEMA


def write_split(root, split, count):
    folder = root / split
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(count):
        rows.append(
            dict(
                example_id=f"{split}-{i}",
                commit_id=f"c-{split}-{i}",
                source_row_index=i,
                repository="smoke/repo",
                commit_hash=f"h-{split}-{i}",
                language="Python",
                license="MIT License",
                file_path="src/a.py",
                change_type="MODIFY",
                file_section_index=0,
                chunk_index=0,
                chunk_count=1,
                source_length=4,
                target_length=3,
                input_ids=[0, 10, 11, 2],
                labels=[0, 12, 2],
            )
        )
    pq.write_table(pa.Table.from_pylist(rows, schema=EXAMPLE_SCHEMA), folder / "smoke.parquet")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model-id", default="Salesforce/codet5-small")
    p.add_argument("--revision", required=True)
    p.add_argument("--cache-dir", type=Path)
    p.add_argument(
        "--work-dir", type=Path, help="Persistent directory for repeatable smoke/resume tests."
    )
    p.add_argument(
        "--resume-from-checkpoint", help="Resume this synthetic run from a Trainer checkpoint."
    )
    a = p.parse_args()
    root = a.work_dir or Path(tempfile.mkdtemp(prefix="gitmind-train-smoke-"))
    root.mkdir(parents=True, exist_ok=True)
    write_split(root, "train", 4)
    write_split(root, "validation", 2)
    from gitmind_commit_model.training.runner import run_training

    run_training(
        dataset_dir=root,
        model_id=a.model_id,
        revision=a.revision,
        output_dir=root / "out",
        cache_dir=a.cache_dir,
        epochs=1,
        learning_rate=1e-4,
        batch_size=1,
        gradient_accumulation=1,
        max_target_length=128,
        save_steps=1,
        eval_steps=1,
        logging_steps=1,
        max_train_samples=4,
        max_eval_samples=2,
        resume_from_checkpoint=a.resume_from_checkpoint,
        cpu=True,
    )
    print(f"TRAIN SMOKE TEST PASSED: {root}")


if __name__ == "__main__":
    main()
