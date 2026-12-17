"""
train.py - Training Loop & Vectorized Validation Evaluator for GCT-LM
Enforces <= 5 CPU threads (Lab PC limit), supports all 5-row ablation configurations,
BF16/FP16 AMP, deterministic train/val splitting, exact token-weighted perplexity,
and topology-masked transition evaluation.
"""

import os
import json
import math
import time
import random
import multiprocessing
import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader
from torch.nn.utils.rnn import pad_sequence

from .model import ABLATION_CONFIGS, GCTLM
from .dataset import MAX_CPU_WORKERS_HARD_CAP, PAD_TOKEN


def set_seed(seed: int):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


class TrajectoryDataset(Dataset):
    """
    Dataset wrapping (trip_tokens, time_bin, day_type) tuples.
    Supports 96-slice dictionaries (0..47 weekday, 48..95 weekend).
    """

    def __init__(self, tokenized_dict: dict):
        self.samples = []
        slice_keys = sorted((k for k in tokenized_dict.keys() if k != "metadata"), key=lambda k: int(k))
        for key in slice_keys:
            trips = tokenized_dict[key]
            slice_id = int(key)
            if slice_id >= 48:
                day_type = 1
                time_bin = slice_id - 48
            else:
                day_type = 0
                time_bin = slice_id

            for trip in trips:
                tokens = trip["tokens"] if isinstance(trip, dict) else trip
                if len(tokens) >= 3:
                    if PAD_TOKEN in tokens:
                        raise ValueError(f"Unexpected internal PAD_TOKEN in unpadded sample: {tokens}")
                    self.samples.append((
                        torch.tensor(tokens, dtype=torch.long),
                        time_bin,
                        day_type,
                    ))

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        return self.samples[idx]


def collate_trajectories(batch):
    """Right-pads variable-length trajectory token sequences to max length in batch."""
    sequences, bins, days = zip(*batch)
    padded_seqs = pad_sequence(sequences, batch_first=True, padding_value=PAD_TOKEN)
    time_bins = torch.tensor(bins, dtype=torch.long)
    day_types = torch.tensor(days, dtype=torch.long)
    return padded_seqs, time_bins, day_types


def select_best_device(num_threads: int = None):
    """
    Configures CUDA GPU if functional or falls back to CPU, while strictly capping
    CPU thread usage at MAX_CPU_WORKERS_HARD_CAP (5 threads).
    """
    req_threads = MAX_CPU_WORKERS_HARD_CAP if num_threads is None else int(num_threads)
    eff_threads = min(max(1, req_threads), multiprocessing.cpu_count(), MAX_CPU_WORKERS_HARD_CAP)

    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[var] = str(eff_threads)
    torch.set_num_threads(eff_threads)

    device = torch.device("cpu")
    if torch.cuda.is_available():
        try:
            test_a = torch.randn(4, 4, device="cuda")
            test_b = test_a @ test_a
            _ = test_b.norm().item()
            device = torch.device("cuda")
            props = torch.cuda.get_device_properties(0)
            vram_gb = props.total_memory / (1024 ** 3)
            print(f"[Training Hardware] Activated GPU: {torch.cuda.get_device_name(0)} ({vram_gb:.1f} GB VRAM) | CPU threads cap: {eff_threads}")
        except Exception as e:
            print(f"[Training Hardware] CUDA kernel check failed ({e}); falling back to CPU ({eff_threads} threads).")
    else:
        print(f"[Training Hardware] Activated CPU ({eff_threads} threads capped at max {MAX_CPU_WORKERS_HARD_CAP}).")

    return device, eff_threads


def evaluate_validation(
    model: GCTLM,
    val_loader: DataLoader,
    device: torch.device,
    vocab_size: int,
    pad_token: int = PAD_TOKEN,
    topo_mask=None,
    use_amp: bool = False,
    amp_dtype: torch.dtype = torch.float32,
) -> dict:
    """
    Computes exact token-weighted validation loss & perplexity (full vocab),
    top-1 accuracy, and when topo_mask is supplied, topology-masked perplexity,
    topology-masked top-1 accuracy, and mean illegal transition probability mass.
    """
    model.eval()
    total_nll_full = 0.0
    total_tokens = 0
    total_correct_full = 0

    total_nll_topo = 0.0
    total_road_valid_gt = 0
    total_correct_topo = 0
    total_illegal_mass = 0.0
    total_road_transitions = 0
    invalid_gt_transitions = 0

    road_legal_ids = None
    road_legal_valid = None
    if topo_mask is not None:
        road_legal_ids, road_legal_valid = topo_mask.build_road_legal_table(device)

    with torch.no_grad():
        for input_ids, time_bins, day_types in val_loader:
            input_ids = input_ids.to(device)
            time_bins = time_bins.to(device)
            day_types = day_types.to(device)

            with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
                logits = model(input_ids, time_bins, day_types)

            shift_logits = logits[:, :-1, :].float()  # [B, L-1, V]
            shift_labels = input_ids[:, 1:]            # [B, L-1]
            shift_src = input_ids[:, :-1]              # [B, L-1]

            valid_mask = shift_labels != pad_token
            n_valid = int(valid_mask.sum().item())
            if n_valid > 0:
                nll_sum = F.cross_entropy(
                    shift_logits.reshape(-1, vocab_size),
                    shift_labels.reshape(-1),
                    ignore_index=pad_token,
                    reduction="sum",
                )
                total_nll_full += float(nll_sum.item())
                total_tokens += n_valid

                preds_full = shift_logits.argmax(dim=-1)
                total_correct_full += int(((preds_full == shift_labels) & valid_mask).sum().item())

            if topo_mask is not None and n_valid > 0:
                road_mask = (shift_src >= 3) & valid_mask
                if road_mask.any():
                    src_road = shift_src[road_mask]
                    tgt_road = shift_labels[road_mask]
                    logits_road = shift_logits[road_mask]

                    cand_ids = road_legal_ids[src_road]      # [M, D]
                    cand_valid = road_legal_valid[src_road]  # [M, D]
                    has_any_legal = cand_valid.any(dim=1)

                    if has_any_legal.any():
                        src_r = src_road[has_any_legal]
                        tgt_r = tgt_road[has_any_legal]
                        logits_r = logits_road[has_any_legal]
                        c_ids = cand_ids[has_any_legal]
                        c_valid = cand_valid[has_any_legal]

                        # Illegal probability mass under unmasked next-token softmax
                        probs_full = torch.softmax(logits_r, dim=-1)
                        legal_prob_sum = (probs_full.gather(1, c_ids) * c_valid.float()).sum(dim=-1)
                        illegal_mass = (1.0 - legal_prob_sum).clamp(min=0.0, max=1.0)
                        total_illegal_mass += float(illegal_mass.sum().item())
                        total_road_transitions += int(src_r.numel())

                        # Topology-masked log-probabilities & accuracy
                        c_logits = logits_r.gather(1, c_ids).masked_fill(~c_valid, float("-inf"))
                        gt_match = (c_ids == tgt_r.unsqueeze(1)) & c_valid
                        has_valid_gt = gt_match.any(dim=1)
                        invalid_gt_transitions += int((~has_valid_gt).sum().item())

                        if has_valid_gt.any():
                            c_log_probs = torch.log_softmax(c_logits[has_valid_gt], dim=-1)
                            # Zero-out masked/non-GT slots via masked_fill instead of multiplying -inf * 0.0 -> NaN
                            gt_log_prob = c_log_probs.masked_fill(~gt_match[has_valid_gt], 0.0).sum(dim=1)
                            total_nll_topo += float((-gt_log_prob).sum().item())
                            total_road_valid_gt += int(has_valid_gt.sum().item())

                            pred_local = c_logits[has_valid_gt].argmax(dim=-1)
                            pred_tok = c_ids[has_valid_gt].gather(1, pred_local.unsqueeze(1)).squeeze(1)
                            total_correct_topo += int((pred_tok == tgt_r[has_valid_gt]).sum().item())

    avg_val_loss = total_nll_full / max(1, total_tokens)
    val_ppl = math.exp(min(avg_val_loss, 20.0))
    acc_full = (total_correct_full / max(1, total_tokens)) * 100.0

    metrics = {
        "val_loss": float(avg_val_loss),
        "val_perplexity": float(val_ppl),
        "val_top1_acc_full_pct": float(acc_full),
        "val_eval_tokens": int(total_tokens),
    }

    if topo_mask is not None:
        avg_loss_topo = total_nll_topo / max(1, total_road_valid_gt)
        metrics.update({
            "val_loss_topo_masked": float(avg_loss_topo),
            "val_ppl_topo_masked": float(math.exp(min(avg_loss_topo, 20.0))),
            "val_top1_acc_topo_masked_pct": float((total_correct_topo / max(1, total_road_valid_gt)) * 100.0),
            "val_illegal_prob_mass": float(total_illegal_mass / max(1, total_road_transitions)),
            "val_invalid_gt_transitions": int(invalid_gt_transitions),
        })

    return metrics


def train_model(
    tokenized_dict: dict,
    vocab_size: int,
    epochs: int = 5,
    batch_size: int = None,
    lr: float = 5e-4,
    save_dir: str = "models/gct_lm",
    num_threads: int = None,
    ablation: str = "full",
    model_kwargs: dict = None,
    topo_mask=None,
    seed: int = 42,
    split_seed: int = 42,
    checkpoint_name: str = None,
):
    """
    Trains GCT-LM (or an ablation variant) with consistent 90/10 validation splitting,
    exact token-weighted loss, BF16/FP16 AMP, and rich checkpoint metadata.
    """
    if ablation not in ABLATION_CONFIGS:
        raise ValueError(f"Unknown ablation '{ablation}'. Valid options: {sorted(ABLATION_CONFIGS.keys())}")

    os.makedirs(save_dir, exist_ok=True)
    set_seed(seed)
    device, eff_threads = select_best_device(num_threads)

    if batch_size is None:
        batch_size = 256 if device.type == "cuda" else 128

    # Fixed validation split across all ablations via split_seed
    full_dataset = TrajectoryDataset(tokenized_dict)
    total_samples = len(full_dataset)
    if total_samples < 2:
        raise ValueError(f"Dataset too small for train/val split: {total_samples} samples.")
    val_size = min(total_samples - 1, max(1, int(0.10 * total_samples)))
    train_size = total_samples - val_size

    train_set, val_set = torch.utils.data.random_split(
        full_dataset,
        [train_size, val_size],
        generator=torch.Generator().manual_seed(int(split_seed)),
    )

    print(f"[Training:{ablation}] Dataset: {total_samples:,} trips ({train_size:,} train, {val_size:,} val)")
    print(f"[Training:{ablation}] Batch size: {batch_size} | Device: {device} | Threads: {eff_threads} | Seed: {seed}")

    train_loader = DataLoader(
        train_set,
        batch_size=batch_size,
        shuffle=True,
        collate_fn=collate_trajectories,
        num_workers=0,
        pin_memory=(device.type == "cuda"),
    )
    val_loader = DataLoader(
        val_set,
        batch_size=batch_size,
        shuffle=False,
        collate_fn=collate_trajectories,
        num_workers=0,
        pin_memory=(device.type == "cuda"),
    )

    ab_cfg = ABLATION_CONFIGS[ablation]
    init_kwargs = {
        "vocab_size": vocab_size,
        "d_model": 256,
        "n_heads": 8,
        "n_layers": 4,
        "d_ff": 1024,
        "max_len": 256,
        "use_harmonic_time": ab_cfg["use_harmonic_time"],
        "use_day_type": ab_cfg["use_day_type"],
        "use_pos_embed": ab_cfg["use_pos_embed"],
        "context_window": ab_cfg["context_window"],
    }
    if model_kwargs:
        init_kwargs.update(model_kwargs)

    model = GCTLM(**init_kwargs).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, epochs))

    use_amp = device.type == "cuda"
    use_bf16 = bool(use_amp and torch.cuda.is_bf16_supported())
    amp_dtype = torch.bfloat16 if use_bf16 else (torch.float16 if use_amp else torch.float32)
    scaler = torch.amp.GradScaler("cuda", enabled=(use_amp and not use_bf16))

    total_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"[Training:{ablation}] Model params: {total_params:,} | AMP: {amp_dtype if use_amp else 'fp32'}")

    model_config = model.get_config()
    training_log = {
        "metadata": {
            "ablation": ablation,
            "description": ab_cfg["description"],
            "epochs": int(epochs),
            "batch_size": int(batch_size),
            "learning_rate": float(lr),
            "seed": int(seed),
            "split_seed": int(split_seed),
            "total_params": int(total_params),
            "train_samples": int(train_size),
            "val_samples": int(val_size),
            "device": str(device),
            "amp_dtype": str(amp_dtype),
            "num_threads": int(eff_threads),
            "model_config": model_config,
        },
        "history": [],
    }

    if checkpoint_name is None:
        checkpoint_name = "gct_lm_best.pt" if ablation == "full" else f"gct_lm_{ablation}_best.pt"
    best_model_path = os.path.join(save_dir, checkpoint_name)

    best_val_loss = float("inf")
    best_metrics = {}
    start_time = time.time()

    for epoch in range(1, epochs + 1):
        epoch_start = time.time()
        model.train()
        train_nll_total = 0.0
        train_tokens_total = 0

        for input_ids, time_bins, day_types in train_loader:
            input_ids = input_ids.to(device)
            time_bins = time_bins.to(device)
            day_types = day_types.to(device)

            valid_tokens = int((input_ids[:, 1:] != PAD_TOKEN).sum().item())
            optimizer.zero_grad()

            with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
                loss = model.compute_loss(input_ids, time_bins, day_types, reduction="mean")

            if scaler.is_enabled():
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
            else:
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()

            train_nll_total += float(loss.item()) * max(1, valid_tokens)
            train_tokens_total += max(1, valid_tokens)

        scheduler.step()
        avg_train_loss = train_nll_total / max(1, train_tokens_total)

        val_metrics = evaluate_validation(
            model=model,
            val_loader=val_loader,
            device=device,
            vocab_size=vocab_size,
            pad_token=PAD_TOKEN,
            topo_mask=topo_mask,
            use_amp=use_amp,
            amp_dtype=amp_dtype,
        )
        epoch_time = time.time() - epoch_start
        avg_val_loss = val_metrics["val_loss"]
        val_ppl = val_metrics["val_perplexity"]

        topo_msg = ""
        if "val_ppl_topo_masked" in val_metrics:
            topo_msg = (
                f" | Topo PPL: {val_metrics['val_ppl_topo_masked']:.2f}"
                f" | Topo Acc: {val_metrics['val_top1_acc_topo_masked_pct']:.1f}%"
                f" | Illegal Mass: {val_metrics['val_illegal_prob_mass']*100:.2f}%"
            )

        print(
            f"Epoch {epoch:02d}/{epochs:02d} | Train Loss: {avg_train_loss:.4f} | "
            f"Val Loss: {avg_val_loss:.4f} | Val PPL: {val_ppl:.2f}{topo_msg} | Time: {epoch_time:.1f}s"
        )

        epoch_record = {
            "epoch": int(epoch),
            "train_loss": round(avg_train_loss, 5),
            "val_loss": round(avg_val_loss, 5),
            "val_perplexity": round(val_ppl, 3),
            "val_top1_acc_full_pct": round(val_metrics["val_top1_acc_full_pct"], 2),
            "epoch_time_seconds": round(epoch_time, 2),
            "lr": float(scheduler.get_last_lr()[0]),
        }
        if "val_ppl_topo_masked" in val_metrics:
            epoch_record.update({
                "val_loss_topo_masked": round(val_metrics["val_loss_topo_masked"], 5),
                "val_ppl_topo_masked": round(val_metrics["val_ppl_topo_masked"], 3),
                "val_top1_acc_topo_masked_pct": round(val_metrics["val_top1_acc_topo_masked_pct"], 2),
                "val_illegal_prob_mass": round(val_metrics["val_illegal_prob_mass"], 5),
                "val_invalid_gt_transitions": int(val_metrics["val_invalid_gt_transitions"]),
            })
        training_log["history"].append(epoch_record)

        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            best_metrics = dict(val_metrics)
            torch.save(
                {
                    "epoch": int(epoch),
                    "ablation": str(ablation),
                    "seed": int(seed),
                    "split_seed": int(split_seed),
                    "vocab_size": int(vocab_size),
                    "model_config": model_config,
                    "model_state_dict": model.state_dict(),
                    "optimizer_state_dict": optimizer.state_dict(),
                    "val_loss": float(best_val_loss),
                    "val_perplexity": float(val_ppl),
                    "val_top1_acc_full_pct": float(val_metrics["val_top1_acc_full_pct"]),
                    "val_loss_topo_masked": float(val_metrics.get("val_loss_topo_masked", 0.0)),
                    "val_ppl_topo_masked": float(val_metrics.get("val_ppl_topo_masked", 0.0)),
                    "val_top1_acc_topo_masked_pct": float(val_metrics.get("val_top1_acc_topo_masked_pct", 0.0)),
                    "val_illegal_prob_mass": float(val_metrics.get("val_illegal_prob_mass", 0.0)),
                },
                best_model_path,
            )

    total_training_time = time.time() - start_time
    training_log["metadata"]["total_training_time_seconds"] = round(total_training_time, 2)
    training_log["metadata"]["best_metrics"] = best_metrics

    log_ab_path = os.path.join(save_dir, f"training_log_{ablation}.json")
    with open(log_ab_path, "w", encoding="utf-8") as f:
        json.dump(training_log, f, indent=2)
    if ablation == "full":
        with open(os.path.join(save_dir, "training_log.json"), "w", encoding="utf-8") as f:
            json.dump(training_log, f, indent=2)

    print(f"\n[Training Complete:{ablation}] Time: {total_training_time / 60:.2f} min | Best Val Loss: {best_val_loss:.4f}")
    print(f"Checkpoint: {best_model_path} | Log: {log_ab_path}")
    return best_model_path, training_log
