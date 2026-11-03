"""Dòng lệnh: chạy pipeline hoặc nạp thuyết minh vào kho vector.

  python cli.py pipeline [--dap-an data/ground_truth/dap_an.csv]
  python cli.py nap-vector [--giu-cu]
"""
from __future__ import annotations

import argparse
import json
import sys

from core.config import INTERIM_DIR


class Cli:
    @staticmethod
    def pipeline(a: argparse.Namespace) -> dict:
        from modules.pipeline.services import PipelineRunner
        return PipelineRunner().chay_dong_bo(a.dap_an)

    @staticmethod
    def nap_vector(a: argparse.Namespace) -> dict:
        from modules.rag.services import VectorStore
        return VectorStore().nap_chunks(INTERIM_DIR / "chunks.jsonl", reset=not a.giu_cu)

    @classmethod
    def main(cls, argv: list[str] | None = None) -> int:
        p = argparse.ArgumentParser(description="FinAI CLI")
        sub = p.add_subparsers(dest="lenh", required=True)
        sp = sub.add_parser("pipeline")
        sp.add_argument("--dap-an", default=None)
        sp.set_defaults(ham=cls.pipeline)
        sv = sub.add_parser("nap-vector")
        sv.add_argument("--giu-cu", action="store_true")
        sv.set_defaults(ham=cls.nap_vector)
        a = p.parse_args(argv)
        print(json.dumps(a.ham(a), ensure_ascii=False, indent=2, default=str))
        return 0


if __name__ == "__main__":
    sys.exit(Cli.main())
