"""Torch-backed retriever and generator, matching the Notebook 17/18 inference code.

Imported only when the app starts with real weights; tests never import torch from here.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer

from finevidence.generation.causal import INSTRUCTION, PROGRAM_MARKER, extract_program


def pick_device(name: str = "auto") -> torch.device:
    if name != "auto":
        return torch.device(name)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CrossEncoderRetriever:
    def __init__(self, model_dir: Path, device: torch.device, *, max_length: int = 512) -> None:
        self.device = device
        self.max_length = max_length
        self.tokenizer = AutoTokenizer.from_pretrained(model_dir)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_dir).to(device).eval()

    @torch.no_grad()
    def score(self, question: str, texts: Sequence[str], batch_size: int = 64) -> list[float]:
        scores: list[float] = []
        for start in range(0, len(texts), batch_size):
            batch = list(texts[start : start + batch_size])
            encoded = self.tokenizer(
                [question] * len(batch),
                batch,
                truncation="only_second",
                max_length=self.max_length,
                padding=True,
                return_tensors="pt",
            ).to(self.device)
            with torch.autocast(self.device.type, enabled=self.device.type == "cuda"):
                logits = self.model(**encoded).logits
            scores.extend(torch.softmax(logits.float(), dim=-1)[:, 1].tolist())
        return scores


class LoraProgramGenerator:
    def __init__(
        self,
        pretrained: str,
        adapter_dir: Path,
        device: torch.device,
        *,
        num_beams: int = 4,
        max_new_tokens: int = 64,
        max_source_tokens: int = 1024,
    ) -> None:
        self.device = device
        self.num_beams = num_beams
        self.max_new_tokens = max_new_tokens
        self.max_source_tokens = max_source_tokens
        self.fp16 = device.type == "cuda"
        self.tokenizer = AutoTokenizer.from_pretrained(adapter_dir)
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        base = AutoModelForCausalLM.from_pretrained(
            pretrained, dtype=torch.float16 if self.fp16 else torch.float32
        )
        # Merging the adapter into the base weights computes the same function with less work.
        merged = PeftModel.from_pretrained(base, adapter_dir).merge_and_unload()
        self.model = merged.to(device).eval()
        self.model.config.use_cache = True
        self.marker_ids = self.tokenizer(PROGRAM_MARKER, add_special_tokens=False).input_ids

    @torch.no_grad()
    def beams(self, source: str) -> tuple[list[str], list[float]]:
        ids = self.tokenizer(INSTRUCTION + source, add_special_tokens=False).input_ids
        prompt = [*ids[: self.max_source_tokens], *self.marker_ids]
        input_ids = torch.tensor([prompt], device=self.device)
        with torch.autocast(self.device.type, dtype=torch.float16, enabled=self.fp16):
            generated = self.model.generate(
                input_ids=input_ids,
                attention_mask=torch.ones_like(input_ids),
                max_new_tokens=self.max_new_tokens,
                num_beams=self.num_beams,
                num_return_sequences=self.num_beams,
                do_sample=False,
                pad_token_id=self.tokenizer.pad_token_id,
                eos_token_id=self.tokenizer.eos_token_id,
                output_scores=True,
                return_dict_in_generate=True,
            )
        texts = self.tokenizer.batch_decode(
            generated.sequences[:, len(prompt) :], skip_special_tokens=True
        )
        scores = [round(x, 5) for x in generated.sequences_scores.float().tolist()]
        return [extract_program(text) for text in texts], scores
