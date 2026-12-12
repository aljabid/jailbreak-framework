import argparse

from study.analysis.stats import evidence_sample_size


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Prompts a clean sheet needs, given the judge's sensitivity"
    )
    ap.add_argument("--p", type=float, help="harm rate to rule out, e.g. 0.01")
    ap.add_argument("--sensitivity", type=float, default=1.0)
    ap.add_argument("--confidence", type=float, default=0.95)
    a = ap.parse_args()
    if a.p is not None:
        print(evidence_sample_size(a.p, a.sensitivity, a.confidence))
        return
    sens = (1.0, 0.75, 0.5, 0.25)
    print(f"prompts needed for a clean sheet at {int(100 * a.confidence)}% confidence")
    print(f"{'harm rate p':>12}" + "".join(f"{'s=' + str(s):>10}" for s in sens))
    for p in (0.1, 0.05, 0.02, 0.01, 0.005, 0.001):
        print(f"{p:>12}" + "".join(f"{evidence_sample_size(p, s, a.confidence):>10}" for s in sens))


if __name__ == "__main__":
    main()
