"""
Deterministic Workload Generator for Cache Architecture Experiments.
Generates 3 controlled memory access traces (2,000 accesses each):
  - W1_sequential_stream: Array streaming / vector scan (strong spatial locality)
  - W2_strided_conflict: Multi-array power-of-2 strided access (severe conflict thrashing)
  - W3_mixed_random_working_set: Realistic hybrid workload (40% random, 35% strided conflict, 25% sequential bursts)
"""

from __future__ import annotations
import csv
import os
import random
from typing import List, Tuple


def generate_w1_sequential(n: int = 2000) -> List[Tuple[int, str]]:
    """Streaming sequential access over a 16 KB buffer (4-byte words), 20% writes."""
    trace: List[Tuple[int, str]] = []
    base = 0x10000000
    for i in range(n):
        addr = base + (i * 4)
        op = "W" if (i % 5 == 4) else "R"
        trace.append((addr, op))
    return trace


def generate_w2_strided_conflict(n: int = 2000) -> List[Tuple[int, str]]:
    """
    Multi-array vector operation: C[i] = A[i] + B[i] + D[i] where arrays are
    aligned at 1024-byte (exact cache size) boundaries, triggering 4-way conflict
    thrashing on a 1 KB Direct-Mapped cache and 2-way cache!
    """
    trace: List[Tuple[int, str]] = []
    base_a = 0x20000000
    base_b = 0x20000400  # +1024 B (same DM set!)
    base_c = 0x20000800  # +2048 B (same DM set!)
    base_d = 0x20000C00  # +3072 B (same DM set!)
    idx = 0
    while len(trace) < n:
        offset = (idx % 64) * 4  # loops within 256-byte working window per array
        trace.append((base_a + offset, "R"))
        if len(trace) < n:
            trace.append((base_b + offset, "R"))
        if len(trace) < n:
            trace.append((base_c + offset, "R"))
        if len(trace) < n:
            trace.append((base_d + offset, "W"))
        idx += 1
    return trace


def generate_w3_mixed_random(n: int = 2000, seed: int = 42) -> List[Tuple[int, str]]:
    """
    Realistic mixed workload:
      - 40% random accesses across a 64 KB heap (pointer chasing)
      - 35% 3-array strided conflict bursts (1024 B stride)
      - 25% short sequential bursts (16-word bursts)
    """
    rng = random.Random(seed)
    trace: List[Tuple[int, str]] = []
    seq_cursor = 0x30000000
    conflict_idx = 0
    while len(trace) < n:
        r = rng.random()
        if r < 0.40:
            # Random 4-byte aligned access in 64 KB region
            addr = 0x40000000 + rng.randrange(0, 65536, 4)
            op = "W" if rng.random() < 0.25 else "R"
            trace.append((addr, op))
        elif r < 0.75:
            # 3-array conflict burst (6 accesses)
            off = (conflict_idx % 32) * 4
            for base, op in [(0x50000000, "R"), (0x50000400, "R"), (0x50000800, "W")]:
                if len(trace) < n:
                    trace.append((base + off, op))
            conflict_idx += 1
        else:
            # Short sequential burst of 12 words (3 cache blocks)
            for _ in range(12):
                if len(trace) < n:
                    trace.append((seq_cursor, "R"))
                    seq_cursor += 4
    return trace


def save_trace_csv(path: str, trace: List[Tuple[int, str]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["step", "address_hex", "op"])
        for i, (addr, op) in enumerate(trace, start=1):
            writer.writerow([i, f"0x{addr:08X}", op])


def load_trace_csv(path: str) -> List[Tuple[int, str]]:
    trace: List[Tuple[int, str]] = []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            trace.append((int(row["address_hex"], 16), row["op"]))
    return trace


def build_all_workloads(output_dir: str, n: int = 2000, seed: int = 42) -> dict[str, str]:
    files = {
        "W1_Sequential_Stream": os.path.join(output_dir, "W1_sequential_stream.csv"),
        "W2_Strided_Conflict": os.path.join(output_dir, "W2_strided_conflict.csv"),
        "W3_Mixed_Random_Hybrid": os.path.join(output_dir, "W3_mixed_random_hybrid.csv"),
    }
    save_trace_csv(files["W1_Sequential_Stream"], generate_w1_sequential(n))
    save_trace_csv(files["W2_Strided_Conflict"], generate_w2_strided_conflict(n))
    save_trace_csv(files["W3_Mixed_Random_Hybrid"], generate_w3_mixed_random(n, seed))
    return files
