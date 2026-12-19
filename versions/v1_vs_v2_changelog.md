# Catatan Revisi Desain: Usulan v1 → Usulan v2 (Reintegrasi)

## Temuan Eksperimen Awal (Usulan v1)
Pada pengujian awal dengan konfigurasi **DM + 4-Entry Victim Cache + Always-On Next-Line Prefetcher (v1)**:
- **W1 (Sequential Stream)**: Sangat baik — Hit Rate 99,95%, AMAT 1,510 siklus.
- **W2 (Strided Conflict 4-Array)**: Gagal mengatasi thrashing secara efektif — Hit Rate hanya 10,85% dan AMAT 20,719 siklus (hampir sama buruknya dengan Baseline 21,000 siklus). Akar masalah: *always-on prefetcher* menembakkan **1.784 prefetch** dengan akurasi hanya **0,39%**, sehingga blok prefetch yang tidak pernah terpakai ikut tergusur ke 4-entry Victim Cache dan mencemari (*pollute*) isi victim cache.
- **W3 (Mixed Random Hybrid)**: Prefetcher mengeluarkan 711 permintaan dengan akurasi hanya 47,54% (373 prefetch terbuang sia-sia di bus memori).

## Umpan Balik Peer Review (2 Mahasiswa di Luar Kelompok)
1. **Reviewer 1 (`[Nama Reviewer 1 / NPM]`)**: Menyoroti bahwa prefetcher tanpa mekanisme filter pada pola akses acak/strided memboroskan bandwidth bus memori dan merusak manfaat Victim Cache. Disarankan menambahkan mekanisme deteksi kepercayaan (*confidence counter*).
2. **Reviewer 2 (`[Nama Reviewer 2 / NPM]`)**: Menyarankan peningkatan ukuran Victim Cache dari 4 ke 8 entri agar mampu menampung konflik 4-array plus blok kerja aktif, serta mencegah blok hasil prefetch yang belum pernah di-hit masuk ke Victim Cache.

## Perubahan Arsitektural pada Revisi v2 (`proposed_v2`)
1. **2-Bit Saturating Confidence Counter (`seq_confidence ∈ [0..3]`)**: Prefetch *next-line* hanya aktif jika counter ≥ 2 (minimal dua akses blok sekuensial berurutan), sehingga mati otomatis pada akses *strided* dan acak.
2. **Unused-Prefetch Victim Bypass Filter**: Menambahkan 1 bit metadata `prefetched_unused` pada jalur L1; jika blok hasil prefetch tergusur sebelum pernah di-hit, blok tersebut langsung dibuang (*bypass*) tanpa masuk ke Victim Cache.
3. **Ekspansi Victim Cache 4 → 8 Entri**: Menambah kapasitas penyangga konflik untuk meredam *4-way conflict thrashing* dengan tambahan biaya relatif terkendali (1,15x → 1,29x).

## Dampak Terukur (v1 → v2)
- **W2 Strided Conflict**: Hit Rate melonjak dari **10,85% → 80,45%**, AMAT turun **72,4%** (20,719 → 5,715 siklus), prefetch sia-sia turun **100%** (1.784 → 0).
- **W3 Mixed Random**: Akurasi prefetch naik dari **47,54% → 87,24%**, jumlah prefetch bus turun **72,4%** (711 → 196).
- **Rata-rata AMAT 3 Workload**: Turun **51,7%** (9,378 → 4,533 siklus) dan **64,3%** lebih cepat dibanding Baseline (12,697 siklus).
