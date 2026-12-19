"""
Cache Subsystem Simulator for Computer Organization & Architecture Final Project.
Universitas Bengkulu - Informatika (Semester V)

Implements four controlled cache architectures with identical 1 KB L1 data capacity
(64 blocks x 16 bytes/block, 32-bit address space):
  1. DirectMappedCache (Baseline)
  2. SetAssociativeCache (Alternative A: 2-Way LRU)
  3. AdaptiveVictimPrefetchCache (Proposed v1: DM + 4-entry Victim + Always-On Next-Line Prefetch)
  4. AdaptiveVictimPrefetchCacheV2 (Proposed v2 Revised: DM + 8-entry Victim + 2-bit Confidence Prefetch + Unused-Prefetch Victim Bypass)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import math


@dataclass
class CacheLine:
    valid: bool = False
    tag: int = 0
    block_addr: int = 0
    dirty: bool = False
    last_used: int = 0
    prefetched_unused: bool = False


@dataclass
class SimulationMetrics:
    architecture: str
    workload: str
    total_accesses: int = 0
    l1_hits: int = 0
    victim_hits: int = 0
    misses: int = 0
    compulsory_misses: int = 0
    conflict_or_capacity_misses: int = 0
    prefetches_issued: int = 0
    useful_prefetches: int = 0
    total_cycles: int = 0
    hardware_cost_score: float = 0.0
    total_sram_bits: int = 0
    comparator_count: int = 0

    @property
    def total_hits(self) -> int:
        return self.l1_hits + self.victim_hits

    @property
    def hit_rate_pct(self) -> float:
        return (self.total_hits / self.total_accesses * 100.0) if self.total_accesses else 0.0

    @property
    def miss_rate_pct(self) -> float:
        return (self.misses / self.total_accesses * 100.0) if self.total_accesses else 0.0

    @property
    def amat_cycles(self) -> float:
        return (self.total_cycles / self.total_accesses) if self.total_accesses else 0.0

    @property
    def prefetch_accuracy_pct(self) -> float:
        return (self.useful_prefetches / self.prefetches_issued * 100.0) if self.prefetches_issued else 0.0

    def to_dict(self) -> Dict[str, object]:
        return {
            "architecture": self.architecture,
            "workload": self.workload,
            "total_accesses": self.total_accesses,
            "l1_hits": self.l1_hits,
            "victim_hits": self.victim_hits,
            "total_hits": self.total_hits,
            "misses": self.misses,
            "compulsory_misses": self.compulsory_misses,
            "conflict_or_capacity_misses": self.conflict_or_capacity_misses,
            "hit_rate_pct": round(self.hit_rate_pct, 2),
            "miss_rate_pct": round(self.miss_rate_pct, 2),
            "amat_cycles": round(self.amat_cycles, 3),
            "total_cycles": self.total_cycles,
            "prefetches_issued": self.prefetches_issued,
            "useful_prefetches": self.useful_prefetches,
            "prefetch_accuracy_pct": round(self.prefetch_accuracy_pct, 2),
            "total_sram_bits": self.total_sram_bits,
            "comparator_count": self.comparator_count,
            "hardware_cost_score": round(self.hardware_cost_score, 2),
        }


class BaseCacheSimulator:
    """Base simulator with shared addressing, latency model, and hardware cost estimation."""

    def __init__(
        self,
        name: str,
        cache_data_bytes: int = 1024,
        block_size_bytes: int = 16,
        ways: int = 1,
        address_bits: int = 32,
        l1_hit_cycles: int = 1,
        victim_hit_cycles: int = 2,
        miss_penalty_cycles: int = 20,
        prefetch_bus_overhead: int = 2,
        victim_entries: int = 0,
        prefetch_mode: str = "none",
        victim_bypass_unused_prefetch: bool = False,
    ) -> None:
        self.name = name
        self.cache_data_bytes = cache_data_bytes
        self.block_size_bytes = block_size_bytes
        self.ways = ways
        self.address_bits = address_bits
        self.l1_hit_cycles = l1_hit_cycles
        self.victim_hit_cycles = victim_hit_cycles
        self.miss_penalty_cycles = miss_penalty_cycles
        self.prefetch_bus_overhead = prefetch_bus_overhead
        self.victim_entries = victim_entries
        self.prefetch_mode = prefetch_mode
        self.victim_bypass_unused_prefetch = victim_bypass_unused_prefetch

        self.num_blocks = cache_data_bytes // block_size_bytes
        self.num_sets = self.num_blocks // ways
        self.offset_bits = int(math.log2(block_size_bytes))
        self.index_bits = int(math.log2(self.num_sets))
        self.tag_bits = address_bits - self.index_bits - self.offset_bits

        self.reset()

    def reset(self) -> None:
        self.sets: List[List[CacheLine]] = [
            [CacheLine() for _ in range(self.ways)] for _ in range(self.num_sets)
        ]
        self.victim_cache: List[CacheLine] = []
        self.seen_blocks: set[int] = set()
        self.tick: int = 0
        self.last_block_addr: Optional[int] = None
        self.seq_confidence: int = 0  # 2-bit saturating counter [0..3]
        self.metrics = SimulationMetrics(architecture=self.name, workload="")
        self._compute_hardware_cost()

    def _compute_hardware_cost(self) -> None:
        """
        Relative hardware cost model normalized to Baseline Direct-Mapped = 1.00.
        Accounts for:
          - L1 Data SRAM bits + Tag + Valid + Dirty + LRU metadata bits
          - Victim Cache Data + Full Block-Tag + Valid + Dirty bits
          - Tag Comparator & Associative Mux logic overhead (weighted in equivalent SRAM-bit units)
          - Prefetcher state register overhead (64 bits for last_addr + 2-bit confidence)
        """
        data_bits_per_block = self.block_size_bytes * 8
        lru_bits_per_line = int(math.ceil(math.log2(self.ways))) if self.ways > 1 else 0
        l1_meta_bits_per_line = self.tag_bits + 2 + lru_bits_per_line  # valid + dirty + lru
        l1_total_bits = self.num_blocks * (data_bits_per_block + l1_meta_bits_per_line)

        victim_tag_bits = self.address_bits - self.offset_bits
        victim_total_bits = self.victim_entries * (data_bits_per_block + victim_tag_bits + 2)
        prefetch_bits = 64 if self.prefetch_mode != "none" else 0

        total_sram = l1_total_bits + victim_total_bits + prefetch_bits
        # Comparators: L1 ways + victim entries (victim is small fully-associative CAM)
        # Note: L1 parallel tag comparators sit on the critical path (higher cost weight than off-path victim CAM)
        l1_comparators = self.ways
        victim_comparators = self.victim_entries
        total_comparators = l1_comparators + victim_comparators

        # Baseline reference (1-way, 0 victim, 0 prefetch)
        base_tag_bits = self.address_bits - int(math.log2(self.num_blocks)) - self.offset_bits
        base_sram = self.num_blocks * (data_bits_per_block + base_tag_bits + 2)
        # Weighted cost: SRAM area + critical-path L1 comparator/mux penalty + victim CAM penalty
        base_weighted = base_sram + 1 * 400
        curr_weighted = total_sram + (l1_comparators * 400) + (victim_comparators * 180) + (150 if self.prefetch_mode != "none" else 0)
        if self.ways > 1:
            # Additional mux & LRU update logic on L1 critical path
            curr_weighted += (self.ways - 1) * 900

        self.metrics.total_sram_bits = total_sram
        self.metrics.comparator_count = total_comparators
        self.metrics.hardware_cost_score = curr_weighted / base_weighted

    def decode_address(self, address: int) -> Tuple[int, int, int, int]:
        addr32 = address & 0xFFFFFFFF
        offset = addr32 & ((1 << self.offset_bits) - 1)
        block_addr = addr32 >> self.offset_bits
        set_idx = block_addr & ((1 << self.index_bits) - 1)
        tag = block_addr >> self.index_bits
        return tag, set_idx, offset, block_addr

    def _insert_victim(self, evicted: CacheLine) -> None:
        if self.victim_entries <= 0 or not evicted.valid:
            return
        if self.victim_bypass_unused_prefetch and evicted.prefetched_unused:
            # Revision v2: Do not pollute victim cache with prefetched blocks that were never used
            return
        # Remove duplicate if already present
        self.victim_cache = [v for v in self.victim_cache if v.block_addr != evicted.block_addr]
        if len(self.victim_cache) >= self.victim_entries:
            # Evict LRU entry in victim cache
            lru_idx = min(range(len(self.victim_cache)), key=lambda i: self.victim_cache[i].last_used)
            self.victim_cache.pop(lru_idx)
        self.victim_cache.append(
            CacheLine(
                valid=True,
                tag=evicted.tag,
                block_addr=evicted.block_addr,
                dirty=evicted.dirty,
                last_used=self.tick,
                prefetched_unused=False,
            )
        )

    def _find_in_victim(self, block_addr: int) -> Optional[int]:
        for idx, line in enumerate(self.victim_cache):
            if line.valid and line.block_addr == block_addr:
                return idx
        return None

    def _install_in_l1(self, tag: int, set_idx: int, block_addr: int, is_write: bool, is_prefetch: bool) -> Optional[CacheLine]:
        cache_set = self.sets[set_idx]
        # Check if already in set (for prefetch safety)
        for line in cache_set:
            if line.valid and line.tag == tag:
                return None

        # Choose invalid way first, else LRU way
        victim_way_idx = None
        for i, line in enumerate(cache_set):
            if not line.valid:
                victim_way_idx = i
                break
        if victim_way_idx is None:
            victim_way_idx = min(range(len(cache_set)), key=lambda i: cache_set[i].last_used)

        evicted = cache_set[victim_way_idx]
        evicted_copy = CacheLine(
            valid=evicted.valid,
            tag=evicted.tag,
            block_addr=evicted.block_addr,
            dirty=evicted.dirty,
            last_used=evicted.last_used,
            prefetched_unused=evicted.prefetched_unused,
        )

        cache_set[victim_way_idx] = CacheLine(
            valid=True,
            tag=tag,
            block_addr=block_addr,
            dirty=is_write,
            last_used=self.tick,
            prefetched_unused=is_prefetch,
        )
        return evicted_copy if evicted_copy.valid else None

    def _maybe_prefetch(self, block_addr: int) -> None:
        if self.prefetch_mode == "none":
            return

        should_prefetch = False
        if self.prefetch_mode == "always_next_line":
            should_prefetch = True
        elif self.prefetch_mode == "confidence_2bit":
            # Fire only when 2-bit saturating confidence counter >= 2
            should_prefetch = self.seq_confidence >= 2

        if not should_prefetch:
            return

        next_block = (block_addr + 1) & ((1 << (self.address_bits - self.offset_bits)) - 1)
        next_set = next_block & ((1 << self.index_bits) - 1)
        next_tag = next_block >> self.index_bits

        # Skip if next_block already in L1 or Victim Cache
        for line in self.sets[next_set]:
            if line.valid and line.tag == next_tag:
                return
        if self._find_in_victim(next_block) is not None:
            return

        # Issue prefetch into L1
        self.metrics.prefetches_issued += 1
        self.metrics.total_cycles += self.prefetch_bus_overhead
        evicted = self._install_in_l1(next_tag, next_set, next_block, is_write=False, is_prefetch=True)
        if evicted is not None:
            self._insert_victim(evicted)

    def access(self, address: int, op: str = "R") -> str:
        """
        Process a single memory access.
        Returns outcome string: 'L1_HIT', 'VICTIM_HIT', or 'MISS'.
        """
        self.tick += 1
        self.metrics.total_accesses += 1
        is_write = op.upper() == "W"
        tag, set_idx, _, block_addr = self.decode_address(address)

        # Update sequential confidence tracker (for v2 prefetcher)
        if self.last_block_addr is not None:
            if block_addr == self.last_block_addr + 1:
                self.seq_confidence = min(3, self.seq_confidence + 1)
            elif block_addr != self.last_block_addr:
                self.seq_confidence = max(0, self.seq_confidence - 1)
        self.last_block_addr = block_addr

        # 1. Check L1 Cache
        for line in self.sets[set_idx]:
            if line.valid and line.tag == tag:
                self.metrics.l1_hits += 1
                self.metrics.total_cycles += self.l1_hit_cycles
                line.last_used = self.tick
                if is_write:
                    line.dirty = True
                if line.prefetched_unused:
                    self.metrics.useful_prefetches += 1
                    line.prefetched_unused = False
                    # Trigger next-line prefetch on useful prefetch hit (stream continuation)
                    self._maybe_prefetch(block_addr)
                self.seen_blocks.add(block_addr)
                return "L1_HIT"

        # 2. Check Victim Cache (if enabled)
        v_idx = self._find_in_victim(block_addr)
        if v_idx is not None:
            victim_line = self.victim_cache.pop(v_idx)
            self.metrics.victim_hits += 1
            self.metrics.total_cycles += self.victim_hit_cycles
            evicted = self._install_in_l1(tag, set_idx, block_addr, is_write=(is_write or victim_line.dirty), is_prefetch=False)
            if evicted is not None:
                self._insert_victim(evicted)
            self.seen_blocks.add(block_addr)
            return "VICTIM_HIT"

        # 3. Cache Miss
        self.metrics.misses += 1
        if block_addr not in self.seen_blocks:
            self.metrics.compulsory_misses += 1
            self.seen_blocks.add(block_addr)
        else:
            self.metrics.conflict_or_capacity_misses += 1

        self.metrics.total_cycles += self.l1_hit_cycles + self.miss_penalty_cycles
        evicted = self._install_in_l1(tag, set_idx, block_addr, is_write=is_write, is_prefetch=False)
        if evicted is not None:
            self._insert_victim(evicted)

        # Prefetch on miss (if enabled & confidence met)
        self._maybe_prefetch(block_addr)
        return "MISS"

    def run_trace(self, trace: List[Tuple[int, str]], workload_name: str) -> SimulationMetrics:
        self.reset()
        self.metrics.workload = workload_name
        for addr, op in trace:
            self.access(addr, op)
        return self.metrics


def create_simulator(arch_key: str, cfg: Dict[str, object]) -> BaseCacheSimulator:
    arch = cfg["architectures"][arch_key]
    lat = cfg["latency_model_cycles"]
    return BaseCacheSimulator(
        name=arch["name"],
        cache_data_bytes=cfg["cache_data_bytes"],
        block_size_bytes=cfg["block_size_bytes"],
        ways=arch["ways"],
        address_bits=cfg["address_bits"],
        l1_hit_cycles=lat["l1_hit"],
        victim_hit_cycles=lat["victim_hit"],
        miss_penalty_cycles=lat["main_memory_miss_penalty"],
        prefetch_bus_overhead=lat["prefetch_bus_overhead"],
        victim_entries=arch.get("victim_entries", 0),
        prefetch_mode=arch.get("prefetch_mode", "none"),
        victim_bypass_unused_prefetch=arch.get("victim_bypass_unused_prefetch", False),
    )
