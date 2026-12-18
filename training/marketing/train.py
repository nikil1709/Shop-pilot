"""Local LoRA SFT. Pass an already downloaded, trusted chat-model directory."""

import argparse
import json
import shutil
from pathlib import Path


def guarded_model_directory(model: Path, output: Path):
    if not (model / "config.json").is_file():
        raise SystemExit("Provide a downloaded local chat-model directory with config.json")
    if output.exists() and not output.is_dir():
        raise SystemExit("Output must be a directory")
    destination = next(parent for parent in [output, *output.parents] if parent.exists())
    weight_bytes = sum(file.stat().st_size for file in model.glob("*.safetensors"))
    if not weight_bytes:
        raise SystemExit("Provide local safetensors model weights")
    if shutil.disk_usage(destination).free < max(2 * 1024**3, weight_bytes):
        raise SystemExit("Insufficient free disk space at the checkpoint destination")
    return weight_bytes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=float, default=2)
    parser.add_argument("--learning-rate", type=float, default=0.0002)
    parser.add_argument("--max-length", type=int, default=2048)
    parser.add_argument("--rank", type=int, default=8)
    parser.add_argument("--accumulation", type=int, default=8)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not args.resume and args.output.exists() and any(args.output.iterdir()):
        raise SystemExit("Use an empty output directory or pass --resume to continue training")
    weight_bytes = guarded_model_directory(args.model, args.output)

    import psutil
    import torch
    from datasets import load_dataset
    from peft import LoraConfig, get_peft_model
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        DataCollatorForSeq2Seq,
        Trainer,
        TrainingArguments,
    )

    if psutil.virtual_memory().available < max(4 * 1024**3, 2 * weight_bytes):
        raise SystemExit("Insufficient available system RAM for local training")
    use_cuda = torch.cuda.is_available()
    if use_cuda and torch.cuda.mem_get_info()[0] < 3 * weight_bytes + 1024**3:
        raise SystemExit("Insufficient available GPU memory for this unquantized LoRA model")
    data_files = {
        split: str(args.dataset / f"{split}.jsonl") for split in ("train", "validation", "test")
    }
    records = load_dataset("json", data_files=data_files)
    families = [{item["category"] for item in records[split]["metadata"]} for split in data_files]
    ids = [{item["id"] for item in records[split]["metadata"]} for split in data_files]
    for groups in (families, ids):
        if any(groups[i] & groups[j] for i, j in [(0, 1), (0, 2), (1, 2)]):
            raise SystemExit("Train, validation and test must remain disjoint")

    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    if not tokenizer.chat_template:
        raise SystemExit("Select an instruction-tuned model with a chat template")
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    def encode(row):
        prompt = tokenizer.apply_chat_template(
            row["messages"][:-1],
            tokenize=True,
            add_generation_prompt=True,
            return_dict=False,
        )
        tokens = tokenizer.apply_chat_template(row["messages"], tokenize=True, return_dict=False)
        if tokens[: len(prompt)] != prompt or len(tokens) <= len(prompt):
            raise ValueError("Model chat template must align assistant generation with SFT tokens")
        if len(tokens) > args.max_length:
            raise ValueError("Increase --max-length or shorten the training examples")
        return {"input_ids": tokens, "labels": [-100] * len(prompt) + tokens[len(prompt) :]}

    encoded = records.map(encode, remove_columns=records["train"].column_names)
    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        local_files_only=True,
        use_safetensors=True,
        torch_dtype=torch.float16 if use_cuda else torch.float32,
    )
    model.config.use_cache = False
    model = get_peft_model(
        model,
        LoraConfig(
            r=args.rank,
            lora_alpha=2 * args.rank,
            lora_dropout=0.05,
            target_modules="all-linear",
            task_type="CAUSAL_LM",
        ),
    )
    trainer = Trainer(
        model=model,
        train_dataset=encoded["train"],
        eval_dataset=encoded["validation"],
        data_collator=DataCollatorForSeq2Seq(tokenizer),
        args=TrainingArguments(
            output_dir=str(args.output),
            eval_strategy="epoch",
            save_strategy="epoch",
            logging_strategy="steps",
            logging_steps=10,
            save_total_limit=2,
            load_best_model_at_end=True,
            report_to="none",
            num_train_epochs=args.epochs,
            learning_rate=args.learning_rate,
            per_device_train_batch_size=1,
            per_device_eval_batch_size=1,
            gradient_accumulation_steps=args.accumulation,
            gradient_checkpointing=True,
            fp16=use_cuda,
            use_cpu=not use_cuda,
            gradient_checkpointing_kwargs={"use_reentrant": False},
        ),
    )
    trainer.train(resume_from_checkpoint=args.resume)
    trainer.save_model(args.output / "adapter")
    tokenizer.save_pretrained(args.output / "adapter")
    metrics = trainer.evaluate(encoded["test"], metric_key_prefix="test")
    (args.output / "test_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
