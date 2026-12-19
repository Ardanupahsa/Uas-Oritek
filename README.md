# Adaptive Victim-Prefetch Cache (DM-VB-SAP) — Project Akhir Organisasi dan Arsitektur Komputer

**Program Studi Informatika — Fakultas Teknik — Universitas Bengkulu**  
**Pendekatan:** Project-Based Learning + Transformative Learning (Target Kognitif C6 — Creating)  
**Tim:** Muhammad Azhar Robbani (G1A025032), Maqbul Fath (G1A025056), Ardanu Pahsa Daniswara (G1A025106)

## 1. Ringkasan Arsitektur
Proyek ini merancang, mensimulasikan, menguji, dan merevisi subsistem **L1 Data Cache 1 KB (64 blok × 16 byte, ruang alamat 32-bit)** untuk mengatasi *conflict thrashing* pada akses *strided* sekaligus meminimalkan *compulsory miss* pada akses sekuensial tanpa membayar biaya komparator jalur kritis setinggi cache asosiatif penuh.

Empat konfigurasi arsitektur dibandingkan dalam kondisi awal terkontrol (*cold cache*, kapasitas data L1 identik 1.024 byte):
1. **Baseline (`baseline_dm`)**: Direct-Mapped 1-Way (64 set × 1 way).
2. **Alternatif A (`alt_a_2way`)**: 2-Way Set-Associative LRU (32 set × 2 way).
3. **Usulan v1 (`proposed_v1`)**: Direct-Mapped + 4-Entry Fully-Associative Victim Cache + Always-On Next-Line Prefetcher.
4. **Usulan v2 — Revisi (`proposed_v2`)**: Direct-Mapped + 8-Entry Victim Cache + **2-Bit Saturating Confidence-Gated Next-Line Prefetcher** + **Unused-Prefetch Victim Bypass Filter**.

## 2. Struktur Repository
```text
repo_oak_cache/
├── config.json                     # Parameter cache, model latensi siklus, dan konfigurasi arsitektur
├── run_experiments.py              # Skrip utama eksperimen 3 workload + generator grafik Matplotlib
├── README.md                       # Dokumentasi reproduksibilitas & asumsi model
├── LICENSE                         # Lisensi MIT
├── src/
│   ├── cache_sim.py                # Implementasi simulator 4 arsitektur cache & model biaya relatif
│   └── workloads.py                # Generator deterministik 3 workload terkontrol (seed=42)
├── tests/
│   └── test_functional.py          # 8 skenario uji fungsional termasuk kasus batas
├── workloads/                      # Data uji trace alamat memori (CSV, 2.000 akses/workload)
├── results/                        # Hasil eksperimen (CSV, JSON, laporan uji, grafik PNG)
├── diagrams/
│   └── block_diagram.svg           # Diagram blok arsitektur Baseline vs Usulan v2
└── versions/
    └── v1_vs_v2_changelog.md       # Dokumentasi revisi desain berbasis bukti & peer review
```

## 3. Cara Menjalankan & Mengulang Eksperimen
Prasyarat: Python 3.9+, `matplotlib`, `numpy`.

```bash
# 1. Jalankan verifikasi fungsional (8 skenario termasuk kasus batas)
python3 tests/test_functional.py

# 2. Jalankan eksperimen komparatif pada 3 workload terkontrol & bangun grafik
python3 run_experiments.py
```

Output tersimpan otomatis di `results/functional_test_report.txt`, `results/experiment_summary.csv`, `results/experiment_summary.json`, dan `results/charts/`.

## 4. Asumsi Model & Batas Simulasi
- **Model latensi deterministik berbasis siklus (bukan waktu fisik nanodetik)**: L1 Hit = 1 siklus, Victim Hit = 2 siklus, Miss Penalty ke memori utama = 20 siklus, overhead bus prefetch = 2 siklus. Simulator tidak mengklaim waktu eksekusi fisik perangkat keras tanpa sintesis/validasi silikon.
- **Ruang lingkup**: Hanya mensimulasikan subsistem L1 Data Cache (single-core, tanpa protokol koherensi multi-core atau translasi TLB/memori virtual).
- **Model biaya relatif**: Dinormalisasi terhadap Baseline Direct-Mapped (`1.00x`) berdasarkan total bit SRAM (data + tag + valid/dirty/LRU + victim + prefetcher) dan bobot komparator jalur kritis vs *off-path* victim CAM.

## 5. Dokumentasi Penggunaan AI Generatif & Lisensi
AI generatif (Google Gemini) digunakan sebagai alat bantu penyusunan kerangka kode simulasi, verifikasi analisis statistik, dan penyusunan dokumentasi akademik. Seluruh logika simulator, skenario pengujian fungsional (8/8 PASS), trace workload, serta hasil metrik dieksekusi dan diverifikasi secara langsung menggunakan interpreter Python lokal tanpa rekayasa angka. Proyek ini dirilis di bawah **MIT License**.
