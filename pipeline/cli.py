#!/usr/bin/env python3
"""
Unified CLI entry point for the Hebrew OCR & Multi-Format Book Restoration Pipeline.

Usage:
  python -m pipeline.cli split-spreads --pdf raw.pdf --out single_pages.pdf
  python -m pipeline.cli inspect --pdf book.pdf --work-dir /tmp/job
  python -m pipeline.cli preprocess --pdf book.pdf --config /tmp/job/book_config.json --work-dir /tmp/job --toolchain ~/.cache/hebrew-ocr-toolchain
  python -m pipeline.cli prepare-proofread --work-dir /tmp/job --config /tmp/job/book_config.json
  python -m pipeline.cli merge-proofread --work-dir /tmp/job
  python -m pipeline.cli build-all --work-dir /tmp/job --config /tmp/job/book_config.json --toolchain ~/.cache/hebrew-ocr-toolchain --output-dir ./results
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .audit import merge_proofread_sections, run_audit_and_prepare_proofread
from .preprocess import inspect_pdf, run_preprocess_and_baseline, split_rtl_spreads
from .publishers import build_all_formats


def main() -> None:
    parser = argparse.ArgumentParser(description="Hebrew OCR & Multi-Format Book Restoration Pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    p_split = sub.add_parser("split-spreads", help="Split RTL two-up landscape PDF spreads into single pages")
    p_split.add_argument("--pdf", type=Path, required=True)
    p_split.add_argument("--out", type=Path, required=True)
    p_split.add_argument("--aspect-threshold", type=float, default=1.15)

    p_insp = sub.add_parser("inspect", help="Inspect PDF scan dimensions, XObjects, and render sample PNGs")
    p_insp.add_argument("--pdf", type=Path, required=True)
    p_insp.add_argument("--work-dir", type=Path, required=True)
    p_insp.add_argument("--sample-dpi", type=int, default=220)

    p_prep = sub.add_parser("preprocess", help="Preprocess all pages, extract illustrations, and run Tesseract TSV baseline")
    p_prep.add_argument("--pdf", type=Path, required=True)
    p_prep.add_argument("--config", type=Path, required=True)
    p_prep.add_argument("--work-dir", type=Path, required=True)
    p_prep.add_argument("--toolchain", type=Path, required=True)
    p_prep.add_argument("--dpi", type=int, default=300)
    p_prep.add_argument("--batch-size", type=int, default=10)
    p_prep.add_argument("--flatten-illumination", action="store_true")

    p_aud = sub.add_parser("prepare-proofread", help="Audit Vision OCR output and prepare independent proofreading packs")
    p_aud.add_argument("--work-dir", type=Path, required=True)
    p_aud.add_argument("--config", type=Path, default=None)

    p_mrg = sub.add_parser("merge-proofread", help="Merge verified proofreading sections into final_pages_verified.json")
    p_mrg.add_argument("--work-dir", type=Path, required=True)

    p_bld = sub.add_parser("build-all", help="Build and round-trip validate JSON, EPUB 3.3, AZW3, and vector PDF")
    p_bld.add_argument("--work-dir", type=Path, required=True)
    p_bld.add_argument("--config", type=Path, required=True)
    p_bld.add_argument("--toolchain", type=Path, required=True)
    p_bld.add_argument("--output-dir", type=Path, required=True)

    args = parser.parse_args()

    if args.command == "split-spreads":
        res = split_rtl_spreads(args.pdf, args.out, aspect_threshold=args.aspect_threshold)
    elif args.command == "inspect":
        res = inspect_pdf(args.pdf, args.work_dir, sample_dpi=args.sample_dpi)
    elif args.command == "preprocess":
        res = run_preprocess_and_baseline(
            pdf_path=args.pdf,
            config_path=args.config,
            work_dir=args.work_dir,
            toolchain_dir=args.toolchain,
            dpi=args.dpi,
            batch_size=args.batch_size,
            flatten_illumination=args.flatten_illumination,
        )
    elif args.command == "prepare-proofread":
        res = run_audit_and_prepare_proofread(args.work_dir, config_path=args.config)
    elif args.command == "merge-proofread":
        res = merge_proofread_sections(args.work_dir)
    elif args.command == "build-all":
        res = build_all_formats(
            work_dir=args.work_dir,
            config_path=args.config,
            toolchain_dir=args.toolchain,
            output_dir=args.output_dir,
        )
    else:
        raise ValueError(f"Unknown command: {args.command}")

    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
