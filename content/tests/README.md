# Benchmark harness

## Benchmarks

The benchmark harness (`tests/bench.py`) builds deterministic Nife fixtures from `tests/bench/`, plus the `landscape`, `terrain`, and `tone` examples, with `--target linux-x64`. It records compile time, then times warm runs of each program.

```sh
python3 tests/bench.py --nifec build/nifec
python3 tests/bench.py --nifec build/nifec --filter loop,json --runs 9
python3 tests/bench.py --nifec build/nifec --filter datetime --runs 11 --warmup 3
python3 tests/bench.py --nifec build/nifec --no-examples --json build/bench/results.json
python3 tests/bench.py --list
```

Each case checks its deterministic output, or its exit status for stdout-sink formatting runs. Example cases also verify the generated BMP, PPM, or WAV artifact size and SHA-256 on every run. Process launch overhead is included in the reported medians.

The fixtures cover the language and library hot paths: loops, recursion, buffer allocation and access, SSE2 string and buffer scans, JSON validation and lookup, Base64 and hex codecs, CSV parsing, sorting, math, image and PPM codecs, audio and WAV, collections, endian reads, paths, URL and INI parsing, VarInts, text trimming, graphics, formatting, and the example programs. Use the same machine and the same `--runs` and `--warmup` values when comparing compiler revisions.

`tests/rust_parity.py` compiles 15 Rust equivalents from `tests/bench/rust/` with `rustc -O` and reports compile time, runtime, and binary size alongside exact output and artifact checks.

### Memory-view benchmark

The memory-view pair compares `mem_view_parse`, which scans and validates the same 4096-entry JSON buffer and looks up a key through a whole-buffer `in buffer` view, with `mem_view_copy`, which copies with `Bytes.Slice`. Both print checksum `4266347456`. Observed medians: compile 3.32 vs 3.42 ms, run 19.173 vs 21.669 ms (-11.5%), binary 12,712 vs 13,304 B.
