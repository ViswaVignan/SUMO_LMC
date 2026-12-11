"""
model.py - Graph-Constrained Trajectory Language Model (GCT-LM) Architecture
PyTorch implementation of the Causal Transformer with multi-modal embeddings:
(Edge ID + True Integer Diurnal Harmonic Time Bin + Positional + Day Type [Weekday/Weekend]),
configurable ablation modes, and NaN-free causal/banded attention masking.
"""

import math
import torch
import torch.nn as nn
import torch.nn.functional as F


ABLATION_CONFIGS = {
    "full": {
        "use_harmonic_time": True,
        "use_day_type": True,
        "use_pos_embed": True,
        "context_window": None,
        "length_penalty": 0.7,
        "description": "Full GCT-LM (Integer Diurnal Harmonics + Day-Type + Full Causal + gamma=0.7)",
    },
    "no_harmonic_time": {
        "use_harmonic_time": False,
        "use_day_type": True,
        "use_pos_embed": True,
        "context_window": None,
        "length_penalty": 0.7,
        "description": "w/o Harmonic Time (Standard Discrete Bin Embedding)",
    },
    "no_day_type": {
        "use_harmonic_time": True,
        "use_day_type": False,
        "use_pos_embed": True,
        "context_window": None,
        "length_penalty": 0.7,
        "description": "w/o Day-Type Conditioning (Merged Weekday & Weekend)",
    },
    "context_l1": {
        "use_harmonic_time": True,
        "use_day_type": True,
        "use_pos_embed": False,
        "context_window": 1,
        "length_penalty": 0.7,
        "description": "Context L=1 (1st-Order Neural Markov, No Multi-Step History)",
    },
    "no_length_penalty": {
        "use_harmonic_time": True,
        "use_day_type": True,
        "use_pos_embed": True,
        "context_window": None,
        "length_penalty": 0.0,
        "description": "w/o Length Penalty (Full GCT-LM decoded with gamma=0.0)",
    },
}


class HarmonicTimeEmbedding(nn.Module):
    """
    True integer diurnal Fourier harmonic embedding for the 48 30-minute bins of the day.
    Guarantees strict 24-hour circular periodicity f(b + num_bins) == f(b) and smooth
    continuity across midnight (Bin 47 <-> Bin 0) via fixed Fourier basis + learned Linear projection.
    """

    def __init__(self, num_bins: int = 48, d_model: int = 256, num_harmonics: int = 16):
        super().__init__()
        if num_bins < 2:
            raise ValueError(f"num_bins must be >= 2, got {num_bins}")
        if not (1 <= num_harmonics <= num_bins // 2):
            raise ValueError(
                f"num_harmonics must satisfy 1 <= num_harmonics <= num_bins // 2 ({num_bins // 2}), got {num_harmonics}"
            )

        self.num_bins = int(num_bins)
        self.d_model = int(d_model)
        self.num_harmonics = int(num_harmonics)

        bins = torch.arange(self.num_bins, dtype=torch.float32).unsqueeze(1)  # [num_bins, 1]
        freqs = torch.arange(1, self.num_harmonics + 1, dtype=torch.float32).unsqueeze(0)  # [1, K]
        angles = (2.0 * math.pi / float(self.num_bins)) * (bins * freqs)  # [num_bins, K]

        basis = torch.empty(self.num_bins, 2 * self.num_harmonics, dtype=torch.float32)
        basis[:, 0::2] = torch.sin(angles)
        basis[:, 1::2] = torch.cos(angles)
        self.register_buffer("harmonic_basis", basis)

        self.proj = nn.Linear(2 * self.num_harmonics, self.d_model)

    def forward(self, time_bins: torch.Tensor) -> torch.Tensor:
        idx = torch.remainder(time_bins.long(), self.num_bins)
        return self.proj(self.harmonic_basis[idx])


class GCTLM(nn.Module):
    """
    Graph-Constrained Trajectory Language Model.
    Autoregressive causal transformer for urban arterial corridor generation.
    Supports configurable ablations (harmonic vs discrete time, day-type, positional
    embedding, and local context_window=L).
    """

    def __init__(
        self,
        vocab_size: int,
        d_model: int = 256,
        n_heads: int = 8,
        n_layers: int = 4,
        d_ff: int = 1024,
        max_len: int = 256,
        num_time_bins: int = 48,
        num_harmonics: int = 16,
        num_day_types: int = 2,
        dropout: float = 0.1,
        pad_token: int = 0,
        use_harmonic_time: bool = True,
        use_day_type: bool = True,
        use_pos_embed: bool = True,
        context_window: int = None,
    ):
        super().__init__()
        if context_window is not None and context_window < 1:
            raise ValueError(f"context_window must be None or >= 1, got {context_window}")

        self.vocab_size = int(vocab_size)
        self.d_model = int(d_model)
        self.n_heads = int(n_heads)
        self.n_layers = int(n_layers)
        self.d_ff = int(d_ff)
        self.max_len = int(max_len)
        self.num_time_bins = int(num_time_bins)
        self.num_harmonics = int(num_harmonics)
        self.num_day_types = int(num_day_types)
        self.dropout_p = float(dropout)
        self.pad_token = int(pad_token)
        self.use_harmonic_time = bool(use_harmonic_time)
        self.use_day_type = bool(use_day_type)
        self.use_pos_embed = bool(use_pos_embed)
        self.context_window = int(context_window) if context_window is not None else None

        # 1. Multi-Modal Embeddings
        self.edge_embed = nn.Embedding(self.vocab_size, self.d_model, padding_idx=self.pad_token)
        self.pos_embed = nn.Embedding(self.max_len, self.d_model) if self.use_pos_embed else None

        if self.use_harmonic_time:
            self.time_embed = HarmonicTimeEmbedding(
                num_bins=self.num_time_bins, d_model=self.d_model, num_harmonics=self.num_harmonics
            )
        else:
            self.time_embed = nn.Embedding(self.num_time_bins, self.d_model)

        self.day_embed = nn.Embedding(self.num_day_types, self.d_model) if self.use_day_type else None

        self.embed_norm = nn.LayerNorm(self.d_model)
        self.dropout = nn.Dropout(self.dropout_p)

        # 2. Causal Transformer Blocks
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=self.d_model,
            nhead=self.n_heads,
            dim_feedforward=self.d_ff,
            dropout=self.dropout_p,
            activation="gelu",
            batch_first=True,
            norm_first=True,
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=self.n_layers)
        self.final_norm = nn.LayerNorm(self.d_model)

        # 3. Output Projection Head
        self.lm_head = nn.Linear(self.d_model, self.vocab_size, bias=True)

    def get_config(self) -> dict:
        return {
            "vocab_size": self.vocab_size,
            "d_model": self.d_model,
            "n_heads": self.n_heads,
            "n_layers": self.n_layers,
            "d_ff": self.d_ff,
            "max_len": self.max_len,
            "num_time_bins": self.num_time_bins,
            "num_harmonics": self.num_harmonics,
            "num_day_types": self.num_day_types,
            "dropout": self.dropout_p,
            "pad_token": self.pad_token,
            "use_harmonic_time": self.use_harmonic_time,
            "use_day_type": self.use_day_type,
            "use_pos_embed": self.use_pos_embed,
            "context_window": self.context_window,
        }

    @classmethod
    def from_config(cls, config: dict) -> "GCTLM":
        return cls(**config)

    def forward(self, input_ids: torch.Tensor, time_bins: torch.Tensor, day_types: torch.Tensor = None) -> torch.Tensor:
        """
        input_ids: [B, L] right-padded token sequences
        time_bins: [B] time-of-day bin indices (0..47)
        day_types: [B] day-type indices (0 = Weekday, 1 = Weekend). Defaults to 0.
        """
        _, L = input_ids.shape
        device = input_ids.device

        if L > self.max_len:
            raise ValueError(f"Sequence length {L} exceeds model max_len={self.max_len}")

        e_edge = self.edge_embed(input_ids)
        time_idx = torch.remainder(time_bins.long(), self.num_time_bins)
        e_time = self.time_embed(time_idx).unsqueeze(1)
        h = e_edge + e_time

        if self.pos_embed is not None:
            positions = torch.arange(0, L, device=device, dtype=torch.long).unsqueeze(0)
            h = h + self.pos_embed(positions)

        if self.day_embed is not None:
            if day_types is None:
                day_types = torch.zeros_like(time_idx)
            else:
                day_types = torch.clamp(day_types.long(), 0, self.num_day_types - 1)
            h = h + self.day_embed(day_types).unsqueeze(1)

        h = self.embed_norm(h)
        h = self.dropout(h)

        # Sequences are strictly right-padded; pure causal masking ensures valid queries never attend to PAD keys.
        # Avoiding src_key_padding_mask prevents all-(-inf) softmax rows at PAD positions (critical for context_window=1).
        if self.context_window is None:
            causal_mask = nn.Transformer.generate_square_subsequent_mask(L, device=device, dtype=h.dtype)
            hidden = self.transformer(h, mask=causal_mask, is_causal=True)
        else:
            idx = torch.arange(L, device=device)
            row_idx = idx.unsqueeze(1)
            col_idx = idx.unsqueeze(0)
            allowed = (row_idx >= col_idx) & ((row_idx - col_idx) < self.context_window)
            zero_val = torch.zeros((), dtype=h.dtype, device=device)
            neg_inf_val = torch.tensor(float("-inf"), dtype=h.dtype, device=device)
            banded_mask = torch.where(allowed, zero_val, neg_inf_val)
            hidden = self.transformer(h, mask=banded_mask, is_causal=False)

        hidden = self.final_norm(hidden)
        return self.lm_head(hidden)

    def compute_loss(
        self,
        input_ids: torch.Tensor,
        time_bins: torch.Tensor,
        day_types: torch.Tensor = None,
        reduction: str = "mean",
    ) -> torch.Tensor:
        """
        Computes Next-Token Prediction cross-entropy loss.
        """
        logits = self(input_ids, time_bins, day_types)  # [B, L, V]
        shift_logits = logits[:, :-1, :].contiguous().view(-1, self.vocab_size)
        shift_labels = input_ids[:, 1:].contiguous().view(-1)
        return F.cross_entropy(shift_logits, shift_labels, ignore_index=self.pad_token, reduction=reduction)
