#!/usr/bin/env python3
"""Submit and merge a nominal MC23a MET-trigger efficiency run for 2022."""

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

import numpy as np

import plot_met_trigger_efficiency as data
import run_met_trigger_period as slurm
import scan_met_trigger_mc_pilot as mc


CAMPAIGN = "mc23a"
SHAPE = (2, mc.N_BINS)
NORMALIZATION_FIELD = re.compile(
    r"x.?sec|cross.?section|k.?factor|filter.?eff|norm|sum.?of.?weights|sumw", re.I
)


def read_samples(path, *, with_xsec=True):
    """Read selected sample keys and, when requested, effective cross sections in pb."""
    samples = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"dsid", "sim_type"}
        if with_xsec:
            required.add("xsec_eff_pb")
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{path} must have these columns: {', '.join(sorted(required))}.")
        for row in reader:
            dsid = (row["dsid"] or "").strip()
            sim_type = (row["sim_type"] or "").strip()
            key = (dsid, CAMPAIGN, sim_type)
            if not dsid.isascii() or not dsid.isdecimal() or not re.fullmatch(r"[\w-]+", sim_type) or key in samples:
                raise ValueError(f"{path}:{reader.line_num}: invalid or duplicate sample {key}.")
            if not with_xsec:
                samples[key] = None
                continue
            try:
                cross_section = float(row["xsec_eff_pb"] or "")
            except ValueError as exc:
                raise ValueError(f"{path}:{reader.line_num}: invalid effective cross section.") from exc
            if not math.isfinite(cross_section) or cross_section <= 0:
                raise ValueError(f"{path}:{reader.line_num}: expected a positive cross section in pb.")
            samples[key] = cross_section
    if not samples:
        raise ValueError(f"No nominal MC samples selected in {path}.")
    return samples


def read_pmg_cross_sections(path, samples):
    """Look up the effective cross section in pb for every sample in the run."""
    wanted = {key[0] for key in samples}
    cross_sections = {}
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            header = [column.split("/", 1)[0] for column in line.lstrip("# ").strip().split(":")]
            if "dataset_number" in header:
                break
        else:
            raise ValueError(f"{path}: missing the PMG dataset_number header.")
        cross_section_column = "crossSection_pb" if "crossSection_pb" in header else "crossSection"
        required = ("dataset_number", cross_section_column, "genFiltEff", "kFactor")
        if missing := set(required) - set(header):
            raise ValueError(f"{path}: missing PMG columns {sorted(missing)}.")
        dsid_column, *factor_columns = (header.index(column) for column in required)
        last_column = max(dsid_column, *factor_columns)

        for line in stream:
            fields = line.split()
            if not fields or fields[0].startswith("#") or len(fields) <= dsid_column:
                continue
            dsid = fields[dsid_column]
            if dsid not in wanted:
                continue
            if len(fields) <= last_column:
                raise ValueError(f"{path}: incomplete PMG row for DSID {dsid}.")
            try:
                factors = [float(fields[index]) for index in factor_columns]
            except ValueError as exc:
                raise ValueError(f"{path}: invalid PMG factors for DSID {dsid}.") from exc
            value = math.prod(factors)
            if (any(factor <= 0 or not math.isfinite(factor) for factor in factors)
                    or not math.isfinite(value) or value <= 0):
                raise ValueError(f"{path}: expected a positive, finite PMG cross section for DSID {dsid}.")
            previous = cross_sections.setdefault(dsid, value)
            if previous != value:
                raise ValueError(
                    f"{path}: conflicting effective cross sections for DSID {dsid}: {previous:g}, {value:g} pb."
                )

    if missing := wanted - cross_sections.keys():
        raise ValueError(f"{path}: missing cross sections for {len(missing)} DSIDs: {', '.join(sorted(missing))}.")
    return {key: cross_sections[key[0]] for key in samples}


def production_weights(path, samples):
    """Validate the finalized NOSYS denominator for every selected sample."""
    content = path.read_bytes()
    weights = {}
    for line_number, line in enumerate(content.decode("utf-8-sig").splitlines(), 1):
        fields = line.split()
        key = tuple(fields[:3])
        if key not in samples or fields[3:4] != ["NOSYS"]:
            continue
        if key in weights:
            raise ValueError(f"{path}:{line_number}: duplicate NOSYS sum of weights for {key}.")
        if len(fields) != 5:
            raise ValueError(f"{path}:{line_number}: malformed NOSYS row for {key}.")
        try:
            value = float(fields[4])
        except ValueError as exc:
            raise ValueError(f"{path}:{line_number}: invalid sum of weights for {key}.") from exc
        if not math.isfinite(value) or value == 0:
            raise ValueError(f"{path}:{line_number}: nonfinite or zero sum of weights for {key}.")
        weights[key] = value
    missing = set(samples) - weights.keys()
    if missing:
        raise ValueError(f"{path}: missing NOSYS sums of weights for {sorted(missing)}.")
    return weights, hashlib.sha256(content).hexdigest()


def listed_files(path, samples=None):
    files = {key: {} for key in samples} if samples is not None else {}
    owners = {}
    with path.open(encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            fields = line.split(maxsplit=3)
            key = tuple(fields[:3])
            if samples is None:
                if fields[1:2] != [CAMPAIGN]:
                    continue
                if len(key) != 3 or not re.fullmatch(r"[0-9]+", key[0]) or not re.fullmatch(r"[\w-]+", key[2]):
                    raise ValueError(f"{path}:{line_number}: malformed {CAMPAIGN} sample key.")
                files.setdefault(key, {})
            elif key not in samples:
                continue
            if len(fields) != 4:
                raise ValueError(f"{path}:{line_number}: missing ntuple path for {key}.")
            source = (path.parent / fields[3].strip()).resolve(strict=True)
            if not source.is_file():
                raise ValueError(f"{path}:{line_number}: expected a ROOT file at {source}.")
            if owners.setdefault(source, key) != key:
                raise ValueError(f"{path}:{line_number}: {source} is listed under multiple samples.")
            stat = source.stat()
            files[key][source] = {
                "path": str(source), "size_bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns,
            }
    if missing := [key for key, records in files.items() if not records]:
        raise ValueError(f"{path}: no listed ntuples for {missing}.")
    if not files:
        raise ValueError(f"{path}: no listed {CAMPAIGN} ntuples.")
    return files


def normalization_pb(key, cross_section, production_sumw):
    factor = cross_section / production_sumw
    squared_factor = factor * factor
    if not math.isfinite(squared_factor) or squared_factor == 0:
        raise ValueError(f"{key}: effective cross section / production sum is out of range.")
    return factor


def prepare_run(args):
    if args.files_per_job < 1 or args.max_parallel < 1:
        raise ValueError("Files per job and maximum parallel jobs must be positive.")
    mc_dir = args.mc_dir.resolve(strict=True)
    run_dir = args.run_dir.resolve()
    if run_dir.is_relative_to(mc_dir):
        raise ValueError("Choose a run directory outside the shared MC input directory.")

    if not args.per_sample and args.samples_csv is None:
        raise ValueError("Provide --samples-csv with effective cross sections, or select --per-sample.")
    samples = (read_samples(args.samples_csv, with_xsec=not args.per_sample)
               if args.samples_csv is not None else None)
    weights_path = mc_dir / "sum_of_weights.txt"
    files = listed_files(mc_dir / "filelist.txt", samples)
    weights, metadata_digest = production_weights(weights_path, files)
    data.read_csv_counts(args.data_csv)

    sample_records = []
    tasks = []
    for sample_id, (key, sample_files) in enumerate(files.items()):
        records = sorted(sample_files.values(), key=lambda item: -item["size_bytes"])
        task_count = math.ceil(len(records) / args.files_per_job)
        dsid, campaign, sim_type = key
        cross_section = None if args.per_sample else samples[key]
        factor = None if args.per_sample else normalization_pb(key, cross_section, weights[key])
        sample_records.append({
            "dsid": dsid, "campaign": campaign, "sim_type": sim_type,
            "files": len(records), "xsec_eff_pb": cross_section,
            "production_sumw": weights[key], "normalization_pb": factor,
        })
        for index in range(task_count):
            tasks.append({"sample_id": sample_id, "files": records[index::task_count]})

    run_dir.mkdir(parents=True)
    for directory in ("source", "partials", "logs"):
        (run_dir / directory).mkdir()
    for module_path in (__file__, slurm.__file__, data.__file__, mc.__file__):
        shutil.copy2(module_path, run_dir / "source")
    shutil.copy2(args.data_csv, run_dir / "source" / "data_counts.csv")
    slurm.write_json(run_dir / "manifest.json", {
        "bin_edges_GeV": slurm.BIN_EDGES, "production_weights_file": str(weights_path),
        "production_weights_sha256": metadata_digest, "samples": sample_records,
        "tasks": tasks, "max_parallel": args.max_parallel, "account": args.account,
        "per_sample": args.per_sample,
    })
    print(f"Validated nominal production sums for {len(files):,} MC23a samples.")
    print(f"Prepared {len(tasks):,} tasks across {sum(len(group) for group in files.values()):,} ntuples.",
          flush=True)
    return run_dir


def load_manifest(run_dir):
    content = (run_dir / "manifest.json").read_bytes()
    manifest = json.loads(content)
    if manifest["bin_edges_GeV"] != slurm.BIN_EDGES:
        raise ValueError("Manifest bin edges differ from the MC analysis.")
    return manifest, hashlib.sha256(content).hexdigest()


def worker(run_dir, task_id):
    manifest, digest = load_manifest(run_dir)
    if not 0 <= task_id < len(manifest["tasks"]):
        raise ValueError(f"Invalid MC task ID {task_id}.")
    task = manifest["tasks"][task_id]
    slurm.check_inputs(task["files"])
    paths = [Path(record["path"]) for record in task["files"]]
    counts, sumw, sumw2, totals = mc.scan(paths, return_totals=True)
    slurm.check_inputs(task["files"])
    slurm.write_json(slurm.partial_path(run_dir, task_id), {
        "manifest_sha256": digest, "task_id": task_id, **totals,
        "counts": counts.tolist(), "sumw": sumw.tolist(), "sumw2": sumw2.tolist(),
    })


def read_partial(run_dir, digest, task_id):
    payload = json.loads(slurm.partial_path(run_dir, task_id).read_text(encoding="utf-8"))
    if payload["manifest_sha256"] != digest or payload["task_id"] != task_id:
        raise ValueError(f"Partial {task_id} belongs to a different task or manifest.")
    counts, sumw, sumw2 = (np.asarray(payload[key]) for key in ("counts", "sumw", "sumw2"))
    if any(hist.shape != SHAPE or not np.all(np.isfinite(hist)) for hist in (counts, sumw, sumw2)):
        raise ValueError(f"Partial {task_id} has invalid MC histograms.")
    if (not np.issubdtype(counts.dtype, np.integer) or np.any(counts < 0) or np.any(sumw2 < 0)
            or counts.sum() > payload["scanned"] or not math.isfinite(payload["generator_sumw"])):
        raise ValueError(f"Partial {task_id} has inconsistent MC totals.")
    return payload, counts, sumw, sumw2


def pending_tasks(run_dir, manifest, digest):
    missing = []
    for task_id in range(len(manifest["tasks"])):
        if slurm.partial_path(run_dir, task_id).is_file():
            read_partial(run_dir, digest, task_id)
        else:
            missing.append(task_id)
    return missing


def sample_key(sample):
    return sample["dsid"], sample["campaign"], sample["sim_type"]


def summarize_samples(run_dir, manifest, digest, samples):
    partials = {key: [] for key in samples}
    for task_id, task in enumerate(manifest["tasks"]):
        key = sample_key(manifest["samples"][task["sample_id"]])
        if key in partials:
            partials[key].append(read_partial(run_dir, digest, task_id))

    for key, sample in samples.items():
        counts = np.zeros(SHAPE, dtype=np.int64)
        sumw = np.zeros(SHAPE)
        sumw2 = np.zeros(SHAPE)
        scanned = sum(partial[0]["scanned"] for partial in partials[key])
        observed = math.fsum(partial[0]["generator_sumw"] for partial in partials[key])
        for _, task_counts, task_sumw, task_sumw2 in partials[key]:
            counts += task_counts
            sumw += task_sumw
            sumw2 += task_sumw2
        if not np.all(np.isfinite(sumw)) or not np.all(np.isfinite(sumw2)):
            raise ValueError(f"{key}: nonfinite MC histogram.")
        yield counts, sumw, sumw2, {
            **sample, "scanned_entries": scanned, "ntuple_generator_sumw": observed,
            "ntuple_over_production_sumw": observed / sample["production_sumw"],
        }


def combine(summaries):
    counts = np.zeros(SHAPE, dtype=np.int64)
    sumw = np.zeros(SHAPE)
    sumw2 = np.zeros(SHAPE)
    for sample_counts, sample_sumw, sample_sumw2, sample in summaries:
        if not sample["scanned_entries"]:
            raise ValueError(f"No MC entries in the listed ntuples for DSID {sample['dsid']}.")
        factor = sample["normalization_pb"]
        counts += sample_counts
        sumw += sample_sumw * factor
        sumw2 += sample_sumw2 * factor**2
    if not np.all(np.isfinite(sumw)) or not np.all(np.isfinite(sumw2)):
        raise ValueError("Nonfinite MC histogram after production normalization.")
    return counts, sumw, sumw2


def write_combined_efficiency(stage, histograms, data_stats):
    counts, sumw, sumw2 = histograms
    efficiency, error = mc.mc_efficiency(sumw, sumw2)
    if not np.any(np.isfinite(efficiency)):
        raise ValueError("The full run has no bins with a positive total MC weight.")
    stem = "met_trigger_efficiency_mc23a"
    mc.write_csv(stage / f"{stem}.csv", counts, sumw, sumw2, efficiency, error, data_stats)
    mc.write_plot(stage / f"{stem}.png", efficiency, error, data_stats,
                  mc_label="Full MC23a")


def merge(run_dir, samples_csv=None, *, pmg_xsec_db=None):
    manifest, digest = load_manifest(run_dir)
    samples = {sample_key(sample): sample for sample in manifest["samples"]}
    xsec_source = pmg_xsec_db if pmg_xsec_db is not None else samples_csv
    if xsec_source is not None:
        if not manifest.get("per_sample"):
            raise ValueError("Cross-section input at merge is for runs submitted with --per-sample.")
        cross_sections = (read_pmg_cross_sections(pmg_xsec_db, samples) if pmg_xsec_db is not None
                          else read_samples(samples_csv))
        if missing := cross_sections.keys() - samples.keys():
            raise ValueError(f"Samples missing from the original run: {sorted(missing)}.")
        samples = {key: {
            **samples[key], "xsec_eff_pb": cross_section,
            "normalization_pb": normalization_pb(key, cross_section, samples[key]["production_sumw"]),
            "xsec_source": str(xsec_source.resolve()),
        } for key, cross_section in cross_sections.items()}

    frozen_weights = {key: sample["production_sumw"] for key, sample in samples.items()}
    current_weights, _ = production_weights(Path(manifest["production_weights_file"]), frozen_weights)
    if changes := [key for key, value in frozen_weights.items() if current_weights[key] != value]:
        raise ValueError(f"Nominal production sums changed after submission for {changes}.")

    summaries = list(summarize_samples(run_dir, manifest, digest, samples))
    data_stats = data.wilson_intervals(*data.read_csv_counts(run_dir / "source" / "data_counts.csv"))
    per_sample = manifest.get("per_sample", False) and xsec_source is None
    audit = [sample for _, _, _, sample in summaries]
    with TemporaryDirectory(dir=run_dir) as temporary:
        stage = Path(temporary)
        report = stage / ("production_weight_check.csv" if per_sample else "normalization_check.csv")
        with report.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(audit[0]))
            writer.writeheader()
            writer.writerows(audit)
        if per_sample:
            for counts, sumw, sumw2, sample in summaries:
                dsid, campaign, sim_type = sample_key(sample)
                path = stage / f"met_trigger_efficiency_{campaign}_{dsid}_{sim_type}.csv"
                efficiency, error = mc.mc_efficiency(sumw, sumw2)
                mc.write_csv(path, counts, sumw, sumw2, efficiency, error, data_stats)
        else:
            write_combined_efficiency(stage, combine(summaries), data_stats)
        for path in sorted(stage.iterdir()):
            path.replace(run_dir / path.name)
    print(f"Weight audit: {run_dir / report.name}")
    print(f"MC23a outputs: {run_dir}")


def inspect_root_keys(root, directory, prefix=""):
    for key in directory.GetListOfKeys():
        name, class_name = key.GetName(), key.GetClassName()
        print(f"  {prefix}{name} [{class_name}]")
        root_class = root.gROOT.GetClass(class_name)
        if root_class and root_class.InheritsFrom("TDirectory"):
            inspect_root_keys(root, key.ReadObj(), f"{prefix}{name}/")
        elif (root_class and root_class.InheritsFrom("TH1")
              and (name == "metadata" or name.startswith("CutBookkeeper_")
                   or NORMALIZATION_FIELD.search(name))):
            histogram = key.ReadObj()
            print(f"    title {histogram.GetTitle()!r}")
            if histogram.GetDimension() == 1:
                axis = histogram.GetXaxis()
                if axis.GetTitle():
                    print(f"    x axis {axis.GetTitle()!r}")
                for index in range(1, histogram.GetNbinsX() + 1):
                    label = axis.GetBinLabel(index) or "(unlabeled)"
                    print(f"    bin {index} {label}: {histogram.GetBinContent(index):.12g}")
        elif root_class and root_class.InheritsFrom("TTree"):
            tree = key.ReadObj()
            for branch in tree.GetListOfBranches():
                if name != data.TREE_NAME or NORMALIZATION_FIELD.search(branch.GetName()):
                    print(f"    branch {branch.GetName()}")
            user_info = tree.GetUserInfo()
            if user_info:
                for item in user_info:
                    print(f"    user info {item.GetName()} [{item.ClassName()}]")


def inspect_sample(mc_dir, dsid, sim_type):
    sample = dsid, CAMPAIGN, sim_type
    files = listed_files(mc_dir / "filelist.txt", {sample})
    weights, _ = production_weights(mc_dir / "sum_of_weights.txt", {sample})
    print(f"{sample}: {len(files[sample])} files | NOSYS production sumw: {weights[sample]:.12g}")
    root = data.load_root()
    for path in files[sample]:
        print(f"\n{path}")
        source = root.TFile.Open(str(path), "READ")
        if not source:
            raise OSError(f"Could not open ROOT input: {path}")
        try:
            if source.IsZombie():
                raise OSError(f"Invalid ROOT input: {path}")
            inspect_root_keys(root, source)
        finally:
            source.Close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    submit = modes.add_parser("submit")
    submit.add_argument("--mc-dir", required=True, type=Path)
    submit.add_argument("--samples-csv", type=Path,
                        help="Sample list with dsid and sim_type, plus xsec_eff_pb for a combined run")
    submit.add_argument("--per-sample", action="store_true",
                        help="Save per-sample CSVs and partials for a later combined plot; defaults to all listed MC23a samples")
    submit.add_argument("--data-csv", required=True, type=Path)
    submit.add_argument("--run-dir", required=True, type=Path)
    submit.add_argument("--files-per-job", default=8, type=int)
    submit.add_argument("--max-parallel", default=16, type=int)
    submit.add_argument("--account")
    inspect = modes.add_parser("inspect", help="Read ROOT metadata histograms and branch names without scanning events")
    inspect.add_argument("--mc-dir", required=True, type=Path)
    inspect.add_argument("--dsid", default=mc.SAMPLE[0])
    inspect.add_argument("--sim-type", default=mc.SAMPLE[2])
    plot = modes.add_parser("plot", help="Render the efficiency and scale factor from saved CSVs")
    plot.add_argument("--mc-csv", required=True, type=Path)
    plot.add_argument("--data-csv", required=True, type=Path)
    plot.add_argument("--output", required=True, type=Path)
    plot.add_argument("--mc-label", default="MC23a")
    for mode in ("worker", "merge", "resume"):
        subparser = modes.add_parser(mode)
        subparser.add_argument("--run-dir", required=True, type=Path)
        if mode == "worker":
            subparser.add_argument("--task-id", type=int)
        elif mode == "merge":
            source = subparser.add_mutually_exclusive_group()
            source.add_argument("--samples-csv", type=Path,
                                help="Combine selected samples with dsid, sim_type, and xsec_eff_pb")
            source.add_argument("--pmg-xsec-db", type=Path,
                                help="Combine all saved samples using the ATLAS PMG MC23 cross-section table")
    args = parser.parse_args()

    if args.mode == "plot":
        mc.replot_csv(args.mc_csv, args.data_csv, args.output, args.mc_label)
    elif args.mode == "inspect":
        inspect_sample(args.mc_dir.resolve(strict=True), args.dsid, args.sim_type)
    elif args.mode == "worker":
        task_id = args.task_id if args.task_id is not None else int(os.environ["SLURM_ARRAY_TASK_ID"])
        worker(args.run_dir.resolve(), task_id)
    elif args.mode == "merge":
        merge(args.run_dir.resolve(), args.samples_csv, pmg_xsec_db=args.pmg_xsec_db)
    else:
        run_dir = prepare_run(args) if args.mode == "submit" else args.run_dir.resolve()
        slurm.submit_pending(run_dir, load_run=load_manifest, find_pending=pending_tasks,
                             driver_name=Path(__file__).name, job_prefix="met_mc",
                             merge_options=("--licenses=cfs",))


if __name__ == "__main__":
    main()
