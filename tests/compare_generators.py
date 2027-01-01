import json
from pathlib import Path

files = {
    "Python": Path("benchmarks/workloads/maze_50_seed42.json"),
    "C++": Path("benchmarks/workloads/maze_50_seed42_cpp.json"),
    "Rust": Path("benchmarks/workloads/maze_50_seed42_rust.json"),
}

mazes = {
    name: json.loads(path.read_text(encoding="utf-8-sig"))
    for name, path in files.items()
}

reference = mazes["Python"]

print("--- METADATA ---")

for name, maze in mazes.items():
    print("\n" + name)

    for field in ["generator", "width", "height", "seed", "start", "goal"]:
        print("{}: {}".format(field, maze[field] == reference[field]))

print("\n--- GRID COMPATIBILITY ---")

for name, maze in mazes.items():
    print("{} matches Python: {}".format(
        name,
        maze["grid"] == reference["grid"]
    ))

