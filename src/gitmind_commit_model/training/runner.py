from __future__ import annotations
import argparse, json
from pathlib import Path
from datasets import load_dataset
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, DataCollatorForSeq2Seq, Seq2SeqTrainer, Seq2SeqTrainingArguments

def files(path: Path) -> list[str]:
    result = sorted(str(p) for p in path.glob("*.parquet"))
    if not result: raise FileNotFoundError(f"No Parquet shards in {path}")
    return result

def load_split(path: Path, limit: int | None):
    ds = load_dataset("parquet", data_files={"data": files(path)}, split="data")
    missing = {"input_ids", "labels"} - set(ds.column_names)
    if missing: raise ValueError(f"Missing columns: {sorted(missing)}")
    ds = ds.remove_columns([c for c in ds.column_names if c not in {"input_ids", "labels"}])
    return ds.select(range(min(limit, len(ds)))) if limit else ds

def run_training(*, dataset_dir: Path, model_id: str, revision: str, output_dir: Path,
                 cache_dir: Path | None, epochs: float, learning_rate: float,
                 batch_size: int, gradient_accumulation: int, max_target_length: int,
                 save_steps: int, eval_steps: int, logging_steps: int,
                 max_train_samples: int | None = None, max_eval_samples: int | None = None,
                 resume_from_checkpoint: str | None = None, cpu: bool = False):
    import torch
    train = load_split(dataset_dir / "train", max_train_samples)
    valid = load_split(dataset_dir / "validation", max_eval_samples)
    tok = AutoTokenizer.from_pretrained(model_id, revision=revision, cache_dir=str(cache_dir) if cache_dir else None, use_fast=True)
    model = AutoModelForSeq2SeqLM.from_pretrained(model_id, revision=revision, cache_dir=str(cache_dir) if cache_dir else None)
    model.config.use_cache = False
    cuda = torch.cuda.is_available() and not cpu
    bf16 = cuda and torch.cuda.is_bf16_supported()
    fp16 = cuda and not bf16
    if cuda:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    collator = DataCollatorForSeq2Seq(tokenizer=tok, model=model, padding=True, label_pad_token_id=-100, pad_to_multiple_of=8 if cuda else None)
    args = Seq2SeqTrainingArguments(
        output_dir=str(output_dir), num_train_epochs=epochs, learning_rate=learning_rate,
        weight_decay=0.01, warmup_ratio=0.05, per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=1 if cuda else batch_size, gradient_accumulation_steps=gradient_accumulation,
        eval_strategy="steps", eval_steps=eval_steps, save_strategy="steps", save_steps=save_steps,
        save_total_limit=3, logging_steps=logging_steps, predict_with_generate=False,
        generation_max_length=max_target_length, bf16=bf16, fp16=fp16, tf32=cuda,
        gradient_checkpointing=cuda, optim="adamw_torch", dataloader_num_workers=0,
        dataloader_pin_memory=cuda, report_to="none", load_best_model_at_end=True,
        metric_for_best_model="eval_loss", greater_is_better=False, save_safetensors=True,
        seed=42, data_seed=42, use_cpu=not cuda, ddp_find_unused_parameters=False)
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = {"dataset_dir": str(dataset_dir.resolve()), "train_examples": len(train),
        "validation_examples": len(valid), "model_id": model_id, "model_revision": revision,
        "device": "cuda" if cuda else "cpu", "gpu": torch.cuda.get_device_name(0) if cuda else None,
        "batch_size": batch_size, "gradient_accumulation": gradient_accumulation, "epochs": epochs}
    (output_dir / "run_config.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    trainer = Seq2SeqTrainer(model=model, args=args, train_dataset=train, eval_dataset=valid,
                             data_collator=collator, processing_class=tok)
    result = trainer.train(resume_from_checkpoint=resume_from_checkpoint)
    trainer.save_model(str(output_dir / "best-or-final"))
    tok.save_pretrained(output_dir / "best-or-final")
    trainer.save_state()
    trainer.log_metrics("train", result.metrics)
    trainer.save_metrics("train", result.metrics)
    return metadata

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset-dir", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, default=Path("artifacts/runs/codet5-small"))
    p.add_argument("--cache-dir", type=Path)
    p.add_argument("--model-id", default="Salesforce/codet5-small")
    p.add_argument("--revision", required=True)
    p.add_argument("--epochs", type=float, default=3)
    p.add_argument("--learning-rate", type=float, default=5e-5)
    p.add_argument("--batch-size", type=int, default=2)
    p.add_argument("--gradient-accumulation", type=int, default=8)
    p.add_argument("--max-target-length", type=int, default=128)
    p.add_argument("--save-steps", type=int, default=2000)
    p.add_argument("--eval-steps", type=int, default=2000)
    p.add_argument("--logging-steps", type=int, default=100)
    p.add_argument("--max-train-samples", type=int)
    p.add_argument("--max-eval-samples", type=int)
    p.add_argument("--resume-from-checkpoint")
    p.add_argument("--cpu", action="store_true")
    a = p.parse_args()
    run_training(dataset_dir=a.dataset_dir, model_id=a.model_id, revision=a.revision,
        output_dir=a.output_dir, cache_dir=a.cache_dir, epochs=a.epochs,
        learning_rate=a.learning_rate, batch_size=a.batch_size,
        gradient_accumulation=a.gradient_accumulation, max_target_length=a.max_target_length,
        save_steps=a.save_steps, eval_steps=a.eval_steps, logging_steps=a.logging_steps,
        max_train_samples=a.max_train_samples, max_eval_samples=a.max_eval_samples,
        resume_from_checkpoint=a.resume_from_checkpoint, cpu=a.cpu)

if __name__ == "__main__": main()
