import argparse
import json
from pathlib import Path


def load_generator(model_path, adapter_path=None):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        local_files_only=True,
        use_safetensors=True,
    )
    if adapter_path is not None:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter_path, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model.eval()

    def generate(messages, max_new_tokens=1024):
        tokens = tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        )
        with torch.inference_mode():
            result = model.generate(
                **tokens,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        return tokenizer.decode(result[0, tokens["input_ids"].shape[1] :], skip_special_tokens=True)

    return generate


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("prompt", type=Path, help="JSON file with a chat messages array")
    parser.add_argument("--adapter", type=Path)
    args = parser.parse_args()
    print(
        load_generator(args.model, args.adapter)(
            json.loads(args.prompt.read_text(encoding="utf-8"))
        )
    )
