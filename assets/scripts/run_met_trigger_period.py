#!/usr/bin/env python3
"""Process one collision-data period with a Slurm array and merge its MET counts."""

import argparse
import getpass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

import plot_met_trigger_efficiency as analysis


FILE_PATTERN = re.compile(r"\.root(?:\.\d+)?$")
BIN_EDGES = [f"{edge:g}" for edge in analysis.BIN_EDGES]


def write_json(path, payload):
    with TemporaryDirectory(dir=path.parent) as staging:
        temporary = Path(staging) / path.name
        temporary.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n",
                             encoding="utf-8")
        temporary.replace(path)


def discover_files(data_dir):
    files = []
    seen = set()
    for path in sorted(data_dir.iterdir()):
        if not FILE_PATTERN.search(path.name) or not path.is_file():
            continue
        path = path.resolve()
        if path in seen:
            continue
        seen.add(path)
        stat = path.stat()
        files.append({
            "path": str(path),
            "size_bytes": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
        })
    if not files:
        raise ValueError(f"No ROOT ntuples found in {data_dir}")
    return files


def prepare_run(args):
    if args.files_per_job < 1 or args.max_parallel < 1:
        raise ValueError("Files per job and maximum parallel jobs must be positive.")

    data_dir = args.data_dir.resolve(strict=True)
    run_dir = args.run_dir.resolve()
    if run_dir.is_relative_to(data_dir):
        raise ValueError("Choose a run directory outside the shared data directory.")
    files = discover_files(data_dir)
    task_count = math.ceil(len(files) / args.files_per_job)
    groups = [[] for _ in range(task_count)]
    # Distribute large files across tasks, while respecting the file-count limit.
    for index, record in enumerate(sorted(files, key=lambda item: -item["size_bytes"])):
        groups[index % task_count].append(record)

    run_dir.mkdir(parents=True)
    for directory in ("source", "partials", "logs"):
        (run_dir / directory).mkdir()
    shutil.copy2(Path(__file__).resolve(), run_dir / "source" / Path(__file__).name)
    shutil.copy2(Path(analysis.__file__).resolve(),
                 run_dir / "source" / Path(analysis.__file__).name)
    manifest = {
        "data_directory": str(data_dir),
        "label": args.label,
        "bin_edges_GeV": BIN_EDGES,
        "branches": analysis.BRANCHES,
        "max_parallel": args.max_parallel,
        "account": args.account,
        "tasks": groups,
    }
    write_json(run_dir / "manifest.json", manifest)
    print(f"Found {len(files):,} ntuples, {sum(f['size_bytes'] for f in files) / 2**30:.1f} GiB.")
    print(f"Prepared {task_count} tasks with up to {args.files_per_job} files each.",
          flush=True)
    return run_dir


def load_manifest(run_dir):
    content = (run_dir / "manifest.json").read_bytes()
    manifest = json.loads(content)
    if manifest["bin_edges_GeV"] != BIN_EDGES or manifest["branches"] != analysis.BRANCHES:
        raise ValueError("Manifest selection branches or bin edges differ from this script.")
    return manifest, hashlib.sha256(content).hexdigest()


def partial_path(run_dir, task_id):
    return run_dir / "partials" / f"task_{task_id:05d}.json"


def load_partial(run_dir, manifest_digest, task_id):
    payload = json.loads(partial_path(run_dir, task_id).read_text(encoding="utf-8"))
    if payload["manifest_sha256"] != manifest_digest or payload["task_id"] != task_id:
        raise ValueError(f"Partial {task_id} belongs to a different task or manifest.")

    passed = np.asarray(payload["passed"], dtype=np.int64)
    total = np.asarray(payload["total"], dtype=np.int64)
    expected_shape = (len(BIN_EDGES) - 1,)
    if passed.shape != expected_shape or total.shape != expected_shape:
        raise ValueError(f"Partial {task_id} has invalid bin counts.")
    if np.any(passed < 0) or np.any(total < passed):
        raise ValueError(f"Partial {task_id} has inconsistent pass/reference counts.")
    if not 0 <= int(total.sum()) <= payload["reference_entries"] <= payload["scanned"]:
        raise ValueError(f"Partial {task_id} has inconsistent event totals.")
    return payload, passed, total


def pending_tasks(run_dir, manifest, digest):
    missing = []
    for task_id in range(len(manifest["tasks"])):
        if partial_path(run_dir, task_id).is_file():
            load_partial(run_dir, digest, task_id)
        else:
            missing.append(task_id)
    return missing


def check_inputs(records):
    for record in records:
        path = Path(record["path"])
        stat = path.stat()
        if stat.st_size != record["size_bytes"] or stat.st_mtime_ns != record["mtime_ns"]:
            raise ValueError(f"Input changed since manifest creation: {path}")


def worker(run_dir, task_id):
    manifest, digest = load_manifest(run_dir)
    if not 0 <= task_id < len(manifest["tasks"]):
        raise ValueError(f"Task ID out of range: {task_id}")

    output = partial_path(run_dir, task_id)
    if output.is_file():
        load_partial(run_dir, digest, task_id)
        print(f"Task {task_id} already has a valid partial.")
        return

    records = manifest["tasks"][task_id]
    check_inputs(records)
    paths = [Path(record["path"]) for record in records]
    passed, total, scanned, reference_entries = analysis.count_events(
        paths, return_totals=True
    )
    check_inputs(records)
    write_json(output, {
        "manifest_sha256": digest,
        "task_id": task_id,
        "scanned": scanned,
        "reference_entries": reference_entries,
        "passed": passed.tolist(),
        "total": total.tolist(),
    })
    print(f"Saved {output}", flush=True)


def merge(run_dir):
    manifest, digest = load_manifest(run_dir)
    pending = pending_tasks(run_dir, manifest, digest)
    if pending:
        raise ValueError(f"{len(pending)} tasks still lack partials: {pending}")

    total = np.zeros(len(BIN_EDGES) - 1, dtype=np.int64)
    passed = np.zeros_like(total)
    scanned = 0
    reference_entries = 0
    for task_id in range(len(manifest["tasks"])):
        payload, task_passed, task_total = load_partial(run_dir, digest, task_id)
        passed += task_passed
        total += task_total
        scanned += payload["scanned"]
        reference_entries += payload["reference_entries"]

    summary = {
        "files": sum(len(task) for task in manifest["tasks"]),
        "tasks": len(manifest["tasks"]),
        "scanned": scanned,
        "reference_entries": reference_entries,
        "binned_reference_entries": int(total.sum()),
        "invalid_met": reference_entries - int(total.sum()),
        "met_trigger_pass": int(passed.sum()),
        "manifest_sha256": digest,
    }
    efficiency, lower, upper = analysis.wilson_intervals(passed, total)
    csv_path = run_dir / f"{analysis.OUTPUT_STEM}.csv"
    png_path = run_dir / f"{analysis.OUTPUT_STEM}.png"
    with TemporaryDirectory(dir=run_dir) as staging:
        temporary = Path(staging) / csv_path.name
        analysis.write_csv(temporary, passed, total, efficiency, lower, upper)
        temporary.replace(csv_path)
    write_json(run_dir / "summary.json", summary)
    print(json.dumps(summary, indent=2), flush=True)
    print(f"CSV: {csv_path}", flush=True)

    if not total.any():
        raise ValueError("No reference events with valid MET in the full period.")

    # Render after committing the merged counts, so a ROOT failure is recoverable.
    root = analysis.atlas_root()
    with TemporaryDirectory(dir=run_dir) as staging:
        temporary = Path(staging) / png_path.name
        analysis.write_plot(root, temporary, manifest["label"], passed, total,
                            efficiency, lower, upper)
        if not temporary.is_file() or not temporary.stat().st_size:
            raise RuntimeError("ROOT failed to write the PNG.")
        temporary.replace(png_path)
    print(f"PNG: {png_path}", flush=True)


def sbatch(run_dir, manifest, name, command, options):
    job_options = [
        "sbatch", "--parsable", f"--job-name={name}", "--constraint=cpu",
        "--qos=shared", "--nodes=1", "--ntasks=1", "--cpus-per-task=2",
        "--mem=4G", f"--chdir={run_dir}",
    ]
    if manifest["account"]:
        job_options.append(f"--account={manifest['account']}")
    result = subprocess.run(
        job_options + options + ["--wrap", "exec " + shlex.join(command)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise RuntimeError(f"sbatch failed: {result.stderr.strip()}")
    job_id = result.stdout.strip().split(";")[0]
    if not job_id.isdecimal():
        raise RuntimeError(f"Unexpected sbatch job ID: {result.stdout!r}")
    return job_id


def submit_pending(run_dir, *, load_run=load_manifest, find_pending=pending_tasks,
                   driver_name=Path(__file__).name, job_prefix="met_data", merge_options=()):
    manifest, digest = load_run(run_dir)
    jobs_path = run_dir / "jobs.json"
    if jobs_path.exists():
        previous = json.loads(jobs_path.read_text(encoding="utf-8"))
        queue = subprocess.run(
            ["squeue", "--noheader", "--user", getpass.getuser(), "--format=%F"],
            check=True, capture_output=True, text=True,
        ).stdout.split()
        if set(previous.values()).intersection(queue):
            raise RuntimeError("This run already has jobs in the Slurm queue.")

    missing = find_pending(run_dir, manifest, digest)
    driver = run_dir / "source" / driver_name
    command = [sys.executable, "-B", str(driver)]
    jobs = {}
    if missing:
        if len(missing) == len(manifest["tasks"]):
            array_indices = f"0-{len(missing) - 1}"
        else:
            array_indices = ",".join(str(task_id) for task_id in missing)
        jobs["array"] = sbatch(
            run_dir, manifest, f"{job_prefix}_scan",
            command + ["worker", "--run-dir", str(run_dir)],
            [
                f"--array={array_indices}%{manifest['max_parallel']}",
                "--time=02:00:00", "--licenses=cfs",
                f"--output={run_dir / 'logs' / 'scan_%A_%a.log'}",
            ],
        )
        write_json(jobs_path, jobs)
        print(f"Scan array: {jobs['array']}", flush=True)

    options = [
        "--time=00:20:00", f"--output={run_dir / 'logs' / 'merge_%j.log'}", *merge_options,
    ]
    if "array" in jobs:
        options += [f"--dependency=afterok:{jobs['array']}", "--kill-on-invalid-dep=yes"]
    jobs["merge"] = sbatch(
        run_dir, manifest, f"{job_prefix}_merge",
        command + ["merge", "--run-dir", str(run_dir)], options,
    )
    write_json(jobs_path, jobs)
    print(f"Merge job: {jobs['merge']}")
    print(f"Monitor: squeue -j {','.join(jobs.values())}")
    print(f"Run directory: {run_dir}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    submit = modes.add_parser("submit", help="Discover the dataset and submit its jobs")
    submit.add_argument("--data-dir", required=True, type=Path)
    submit.add_argument("--run-dir", required=True, type=Path)
    submit.add_argument("--label", default="Data")
    submit.add_argument("--files-per-job", default=8, type=int)
    submit.add_argument("--max-parallel", default=16, type=int)
    submit.add_argument("--account")
    for mode in ("worker", "merge", "resume"):
        subparser = modes.add_parser(mode)
        subparser.add_argument("--run-dir", required=True, type=Path)
        if mode == "worker":
            subparser.add_argument("--task-id", type=int)

    args = parser.parse_args()
    if args.mode == "submit":
        submit_pending(prepare_run(args))
    elif args.mode == "worker":
        task_id = args.task_id
        if task_id is None:
            task_id = int(os.environ["SLURM_ARRAY_TASK_ID"])
        worker(args.run_dir.resolve(), task_id)
    elif args.mode == "merge":
        merge(args.run_dir.resolve())
    else:
        submit_pending(args.run_dir.resolve())


if __name__ == "__main__":
    main()
