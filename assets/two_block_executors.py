"""Standalone PyTorch implementation of two exact hand-coded counting executors
inside one shared normalization-free two-layer causal Transformer.

Constructs both:
  - theta*_step : step-by-step executor emitting s_1, ..., s_n, ':', s_n, EOS
  - theta*_out  : direct-answer executor emitting ':', s_n, EOS in one shot

Both executors share the exact same architecture, embeddings, and Layer 1 weights,
and achieve 100% exact autoregressive decoding with uniform logit margin > 19.

Usage:
  python two_block_executors.py
  python two_block_executors.py --word-len 4 --num-examples 200
  python two_block_executors.py --word-len 12 --mod 2 --perturb 1e-4 1e-3
  python two_block_executors.py --word-len 1000 --num-examples 32 --batch-size 8
"""

from __future__ import annotations

import argparse
import math
import random
from dataclasses import dataclass

import torch
import torch.nn.functional as F

NUM_HEADS = 3
NUM_BLOCKS = 2
Example = tuple[int, int, tuple[int, ...], list[int]]


@dataclass(frozen=True)
class ResidualSlots:
    """Ten disjoint coordinate slices inside the shared residual stream."""

    tok_letter: slice
    tok_value: slice
    pos: slice
    query: slice
    match: slice
    prev: slice
    match_token: slice
    count: slice
    s0: slice
    out: slice
    total_width: int

    @classmethod
    def build(cls, alphabet: int, mod: int, max_seq_len: int) -> ResidualSlots:
        sizes = (
            ("tok_letter", alphabet),
            ("tok_value", mod),
            ("pos", max_seq_len),
            ("query", alphabet),
            ("match", 1),
            ("prev", mod),
            ("match_token", 1),
            ("count", 1),
            ("s0", mod),
            ("out", mod),
        )
        slices: dict[str, slice] = {}
        offset = 0
        for name, width in sizes:
            slices[name] = slice(offset, offset + width)
            offset += width
        return cls(**slices, total_width=offset)


@dataclass
class Config:
    alphabet: int = 4
    word_len: int = 12
    mod: int = 2
    gap: float = 0.0
    seed: int = 42
    device: str = ""

    def __post_init__(self) -> None:
        if not self.device:
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if self.alphabet < 2 or self.word_len < 1 or self.mod < 2:
            raise ValueError("Require alphabet >= 2, word_len >= 1, and mod >= 2.")

    @property
    def sep_token(self) -> int:
        return self.alphabet + self.mod

    @property
    def colon_token(self) -> int:
        return self.alphabet + self.mod + 1

    @property
    def eos_token(self) -> int:
        return self.alphabet + self.mod + 2

    @property
    def vocab_size(self) -> int:
        return self.alphabet + self.mod + 3

    @property
    def max_seq_len(self) -> int:
        return 2 * self.word_len + 6

    @property
    def mlp_width(self) -> int:
        return max(self.alphabet, 3 * self.mod * (self.word_len + 1), 2 * self.word_len + 1)

    @property
    def slots(self) -> ResidualSlots:
        return ResidualSlots.build(self.alphabet, self.mod, self.max_seq_len)

    @property
    def model_width(self) -> int:
        return self.slots.total_width

    @property
    def routing_gap(self) -> float:
        return self.gap if self.gap > 0 else max(16.0, 3.0 * math.log(8.0 * (self.word_len + 3)))

    @property
    def routing_scale(self) -> float:
        return self.routing_gap * math.sqrt(self.max_seq_len)


def sample_example(rng: random.Random, cfg: Config) -> Example:
    """Sample one modular letter-counting instance (s0, w*, w_1..w_n, s_1..s_n)."""
    s0 = rng.randrange(cfg.mod)
    query = rng.randrange(cfg.alphabet)
    word = tuple(rng.randrange(cfg.alphabet) for _ in range(cfg.word_len))
    states: list[int] = []
    state = s0
    for letter in word:
        state = (state + int(letter == query)) % cfg.mod
        states.append(state)
    return s0, query, word, states


def encode_prompt(example: Example, cfg: Config) -> list[int]:
    """Prompt positions 0..n+2: [s0, w*, w_1, ..., w_n, SEP]."""
    s0, query, word, _ = example
    return [cfg.alphabet + s0, query, *word, cfg.sep_token]


def gold_continuation(example: Example, mode: str, cfg: Config) -> list[int]:
    """Target continuation tokens after SEP for 'step' or 'outcome' mode."""
    _, _, _, states = example
    tail = [cfg.colon_token, cfg.alphabet + states[-1], cfg.eos_token]
    if mode == "outcome":
        return tail
    return [cfg.alphabet + v for v in states] + tail


def zero_params(cfg: Config) -> dict[str, torch.Tensor]:
    """Allocate zero-initialized parameter dictionary for the shared 2-layer Transformer."""
    w, p_len, f_w = cfg.model_width, cfg.max_seq_len, cfg.mlp_width
    params: dict[str, torch.Tensor] = {
        "wte": torch.zeros(cfg.vocab_size, w),
        "wpe": torch.zeros(p_len, w),
        "readout": torch.zeros(cfg.vocab_size, w),
    }
    for block in range(NUM_BLOCKS):
        params[f"{block}.q"] = torch.zeros(NUM_HEADS, p_len, w)
        params[f"{block}.k"] = torch.zeros(NUM_HEADS, p_len, w)
        params[f"{block}.v"] = torch.zeros(NUM_HEADS, w, w)
        params[f"{block}.mlp_in"] = torch.zeros(f_w, w)
        params[f"{block}.mlp_b"] = torch.zeros(f_w)
        params[f"{block}.mlp_out"] = torch.zeros(w, f_w)
    return params


def forward(params: dict[str, torch.Tensor], token_ids: torch.Tensor, cfg: Config) -> torch.Tensor:
    """Normalization-free 2-layer causal Transformer returning logits (B, T, vocab_size)."""
    seq_len = token_ids.shape[1]
    hidden = params["wte"][token_ids] + params["wpe"][:seq_len]
    causal_mask = torch.ones(seq_len, seq_len, dtype=torch.bool, device=token_ids.device).triu(1)
    scale = math.sqrt(cfg.max_seq_len)

    for block in range(NUM_BLOCKS):
        q = torch.einsum("btw,hdw->bhtd", hidden, params[f"{block}.q"])
        k = torch.einsum("btw,hdw->bhtd", hidden, params[f"{block}.k"])
        v = torch.einsum("btw,hvw->bhtv", hidden, params[f"{block}.v"])
        scores = (q @ k.transpose(-1, -2) / scale).masked_fill(causal_mask, -math.inf)
        hidden = hidden + (scores.softmax(dim=-1) @ v).sum(dim=1)
        hidden = hidden + F.relu(hidden @ params[f"{block}.mlp_in"].T + params[f"{block}.mlp_b"]) @ params[f"{block}.mlp_out"].T

    return hidden @ params["readout"].T


def _idx(slot: slice, offset: int = 0) -> int:
    return slot.start + offset


def _set_routing(
    params: dict[str, torch.Tensor],
    block: int,
    head: int,
    targets_by_pos: dict[int, list[int]],
    fallback: int,
    cfg: Config,
) -> None:
    """Route position i to uniform attention over targets_by_pos[i], else fallback."""
    slots = cfg.slots
    params[f"{block}.k"][head, :, slots.pos] = torch.eye(cfg.max_seq_len)
    for query_pos in range(cfg.max_seq_len):
        for key_pos in targets_by_pos.get(query_pos, [fallback]):
            params[f"{block}.q"][head, key_pos, _idx(slots.pos, query_pos)] = cfg.routing_scale


def _build_shared_layer1(cfg: Config) -> dict[str, torch.Tensor]:
    """Embeddings + Layer 1 (identical in theta*_step and theta*_out)."""
    slots = cfg.slots
    params = zero_params(cfg)
    params["wte"][: cfg.alphabet, slots.tok_letter] = torch.eye(cfg.alphabet)
    params["wte"][cfg.alphabet : cfg.alphabet + cfg.mod, slots.tok_value] = torch.eye(cfg.mod)
    params["wpe"][:, slots.pos] = torch.eye(cfg.max_seq_len)

    # Head 0: every context letter position i in {2, ..., n+1} reads w* at position 1.
    _set_routing(params, 0, 0, {pos: [1] for pos in range(2, cfg.word_len + 2)}, fallback=0, cfg=cfg)
    params["0.v"][0][slots.query, slots.tok_letter] = torch.eye(cfg.alphabet)

    # Layer 1 MLP: |Sigma| ReLU AND-gates writing b_t = 1[w_t == w*] into slot 'match'.
    for letter in range(cfg.alphabet):
        params["0.mlp_in"][letter, _idx(slots.tok_letter, letter)] = 1.0
        params["0.mlp_in"][letter, _idx(slots.query, letter)] = 1.0
        params["0.mlp_b"][letter] = -1.5
        params["0.mlp_out"][_idx(slots.match), letter] = 2.0
    return params


def _set_readout(params: dict[str, torch.Tensor], colon_at: int, eos_at: int, cfg: Config) -> dict[str, torch.Tensor]:
    slots = cfg.slots
    params["readout"][cfg.alphabet : cfg.alphabet + cfg.mod, slots.out] = 20.0 * torch.eye(cfg.mod)
    params["readout"][cfg.colon_token, _idx(slots.pos, colon_at)] = 20.0
    params["readout"][cfg.eos_token, _idx(slots.pos, eos_at)] = 20.0
    return params


def build_step_executor(cfg: Config) -> dict[str, torch.Tensor]:
    """Construct exact step-by-step executor theta*_step."""
    n, m, slots = cfg.word_len, cfg.mod, cfg.slots
    params = _build_shared_layer1(cfg)

    # Position n+1+t predicts s_t (t = 1..n); position 2n+2 holds s_n and predicts ':'.
    prev_targets = {n + 1 + t: [0 if t == 1 else n + 1 + t] for t in range(1, n + 1)}
    mark_targets = {n + 1 + t: [1 + t] for t in range(1, n + 1)}
    copy_targets = {2 * n + 3: [2 * n + 2]}

    _set_routing(params, 1, 0, prev_targets, fallback=1, cfg=cfg)
    _set_routing(params, 1, 1, mark_targets, fallback=0, cfg=cfg)
    _set_routing(params, 1, 2, copy_targets, fallback=1, cfg=cfg)

    params["1.v"][0][slots.prev, slots.tok_value] = torch.eye(m)
    params["1.v"][1][slots.match_token, slots.match] = torch.eye(1)
    params["1.v"][2][slots.out, slots.tok_value] = torch.eye(m)

    # Constant-size Layer 2 MLP: 2m units implementing s_t = (s_{t-1} + b_t) mod m.
    u = 0
    for s_val in range(m):
        # No-match unit (b_t = 0): stay at s_val
        params["1.mlp_in"][u, _idx(slots.prev, s_val)] = 1.0
        params["1.mlp_in"][u, _idx(slots.match_token)] = -1.0
        params["1.mlp_b"][u] = -0.5
        params["1.mlp_out"][_idx(slots.out, s_val), u] = 2.0
        u += 1

        # Match unit (b_t = 1): advance to (s_val + 1) mod m
        params["1.mlp_in"][u, _idx(slots.prev, s_val)] = 1.0
        params["1.mlp_in"][u, _idx(slots.match_token)] = 1.0
        params["1.mlp_b"][u] = -1.5
        params["1.mlp_out"][_idx(slots.out, (s_val + 1) % m), u] = 2.0
        u += 1

    return _set_readout(params, colon_at=2 * n + 2, eos_at=2 * n + 4, cfg=cfg)


def build_outcome_executor(cfg: Config) -> dict[str, torch.Tensor]:
    """Construct exact direct-answer executor theta*_out."""
    n, m, slots = cfg.word_len, cfg.mod, cfg.slots
    params = _build_shared_layer1(cfg)
    ans_pos = n + 3  # position holding ':' which predicts s_n

    # Head 0 averages match bits across {2..n+1} and scales by n -> exact match count c.
    # Head 1 copies s_0 from position 0 into slot 's0'. Head 2 is zero.
    _set_routing(params, 1, 0, {ans_pos: list(range(2, n + 2))}, fallback=0, cfg=cfg)
    _set_routing(params, 1, 1, {ans_pos: [0]}, fallback=1, cfg=cfg)
    params["1.v"][0][slots.count, slots.match] = float(n)
    params["1.v"][1][slots.s0, slots.tok_value] = torch.eye(m)

    # Layer 2 MLP: 3m(n+1) gated 3-ReLU hat splines computing (s_0 + c) mod m.
    gate = float(n + 2)
    u = 0
    for s0_val in range(m):
        for match_count in range(n + 1):
            for offset, coef in ((1, 1.0), (0, -2.0), (-1, 1.0)):
                params["1.mlp_in"][u, _idx(slots.count)] = 1.0
                params["1.mlp_in"][u, _idx(slots.s0, s0_val)] = gate
                params["1.mlp_b"][u] = offset - match_count - gate
                params["1.mlp_out"][_idx(slots.out, (s0_val + match_count) % m), u] = coef
                u += 1

    return _set_readout(params, colon_at=n + 2, eos_at=n + 4, cfg=cfg)


@torch.no_grad()
def evaluate_executor(
    params: dict[str, torch.Tensor],
    examples: list[Example],
    mode: str,
    cfg: Config,
    batch_size: int = 64,
) -> tuple[float, float]:
    """Run free-running greedy decoding and return (exact_sequence_acc, min_logit_margin)."""
    exact_hits = 0
    min_margin = math.inf

    for start in range(0, len(examples), batch_size):
        chunk = examples[start : start + batch_size]
        ids = torch.tensor([encode_prompt(ex, cfg) for ex in chunk], device=cfg.device)
        gold = [gold_continuation(ex, mode, cfg) for ex in chunk]
        steps = len(gold[0])

        for step_idx in range(steps):
            logits = forward(params, ids, cfg)[:, -1]  # (B, vocab_size)
            gold_col = torch.tensor([g[step_idx] for g in gold], device=cfg.device)
            true_logits = logits.gather(1, gold_col.unsqueeze(1)).squeeze(1)
            masked = logits.scatter(1, gold_col.unsqueeze(1), -math.inf)
            runner_up = masked.max(dim=-1).values
            min_margin = min(min_margin, float((true_logits - runner_up).min().item()))
            next_tok = logits.argmax(dim=-1, keepdim=True)
            ids = torch.cat([ids, next_tok], dim=1)

        preds = ids[:, cfg.word_len + 3 :].tolist()
        exact_hits += sum(p == g for p, g in zip(preds, gold))

    return exact_hits / len(examples), min_margin


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify hand-coded step and outcome counting Transformers.")
    parser.add_argument("--alphabet", type=int, default=4, help="Alphabet size |Sigma| (default: 4)")
    parser.add_argument("--word-len", type=int, default=12, help="Context word length n (default: 12)")
    parser.add_argument("--mod", type=int, default=2, help="Modulus m (default: 2)")
    parser.add_argument("--num-examples", type=int, default=500, help="Number of random test prompts (default: 500)")
    parser.add_argument("--batch-size", type=int, default=64, help="Evaluation batch size (default: 64)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--perturb", type=float, nargs="*", default=[1e-4, 5e-4], help="Gaussian noise stds to test")
    parser.add_argument("--perturb-draws", type=int, default=5, help="Noise draws per sigma (default: 5)")
    args = parser.parse_args()

    cfg = Config(alphabet=args.alphabet, word_len=args.word_len, mod=args.mod, seed=args.seed)
    rng = random.Random(cfg.seed)
    examples = [sample_example(rng, cfg) for _ in range(args.num_examples)]

    step_params = {k: v.to(cfg.device) for k, v in build_step_executor(cfg).items()}
    out_params = {k: v.to(cfg.device) for k, v in build_outcome_executor(cfg).items()}
    total_params = sum(t.numel() for t in step_params.values())

    # Verify embeddings and Layer 1 are bit-for-bit identical between the two executors.
    shared_keys = ("wte", "wpe", "0.q", "0.k", "0.v", "0.mlp_in", "0.mlp_b", "0.mlp_out")
    max_shared_diff = max((step_params[k] - out_params[k]).abs().max().item() for k in shared_keys)

    delta_bound = (cfg.max_seq_len - 1) * math.exp(-cfg.routing_gap)
    print(
        f"Config: A={cfg.alphabet}, n={cfg.word_len}, m={cfg.mod}, "
        f"d_k={cfg.max_seq_len}, d_model={cfg.model_width}, d_mlp={cfg.mlp_width}, "
        f"params={total_params:,}, device={cfg.device}"
    )
    print(
        f"Routing gap B={cfg.routing_gap:.2f}, off-target mass delta={delta_bound:.2e}, "
        f"max |theta_step - theta_out| on shared trunk={max_shared_diff:.1e}"
    )

    for mode, params in (("step", step_params), ("outcome", out_params)):
        acc, margin = evaluate_executor(params, examples, mode, cfg, batch_size=args.batch_size)
        print(f"  {mode:7s}  exact_acc={acc:.4f}  min_logit_margin={margin:.3f}")
        for sigma in args.perturb:
            gen = torch.Generator(device="cpu").manual_seed(cfg.seed + 30_000)
            worst_acc = 1.0
            worst_margin = math.inf
            for _ in range(args.perturb_draws):
                noisy = {
                    k: t + sigma * torch.randn(t.shape, generator=gen).to(t.device)
                    for k, t in params.items()
                }
                a, mg = evaluate_executor(noisy, examples, mode, cfg, batch_size=args.batch_size)
                worst_acc = min(worst_acc, a)
                worst_margin = min(worst_margin, mg)
            print(
                f"    + N(0, {sigma:g}^2) over {args.perturb_draws} draws: "
                f"worst_exact={worst_acc:.4f}  worst_margin={worst_margin:.3f}"
            )


if __name__ == "__main__":
    main()
