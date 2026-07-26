import time
from src.bench import run_bench
from src.analysis import run_analysis

if __name__ == "__main__":
    t0 = time.time()
    print("=== model-ab-testing-sim v1 ===")

    print("\nPhase 1: Benchmark")
    dfs = run_bench()

    print("\nPhase 2: Analysis")
    run_analysis(dfs)

    print(f"\nTotal time: {time.time() - t0:.1f}s")
    print("Done.")
