#!/usr/bin/env python3
"""Plot the MET-trigger efficiency in the tight one-electron data sample."""

import argparse
from array import array
import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

TREE_NAME = "AnalysisMiniTree"
ELECTRON_PT = "el_pt_NOSYS"
ELECTRON_ETA = "el_eta_NOSYS"
TIGHT_ELECTRON = "el_baselineSelection_TightLH_Tight_VarRad_NOSYS"
ELECTRON_TRIGGER = "R3Monojet_trig_passed_any_1el_NOSYS"
MET_TRIGGER = "R3Monojet_trig_passed_any_met_NOSYS"
MET = "met_met_NOSYS"
BRANCHES = [ELECTRON_PT, ELECTRON_ETA, TIGHT_ELECTRON, ELECTRON_TRIGGER, MET_TRIGGER, MET]
BIN_EDGES = np.r_[np.arange(0, 301, 20), 400, 600, np.inf]
PLOT_EDGES = np.r_[BIN_EDGES[:-1], 700]
OUTPUT_STEM = "met_trigger_efficiency"
VALID_MET = "std::isfinite(meteff_met_gev) && meteff_met_gev >= 0"


def load_root():
    try:
        import ROOT
    except ImportError as exc:
        raise SystemExit("PyROOT is required. Activate the analysis environment with ROOT.") from exc
    ROOT.PyConfig.IgnoreCommandLineOptions = True
    return ROOT


def open_dataframe(files, branches, *, show_paths=False):
    root = load_root()
    workers = int(os.environ.get("SLURM_CPUS_PER_TASK", "1"))
    if workers > 1 and not root.IsImplicitMTEnabled():
        root.EnableImplicitMT(workers)
    root.TH1.SetDefaultSumw2(True)

    populated = []
    entries = 0
    for path in files:
        source = root.TFile.Open(str(path), "READ")
        if not source:
            raise OSError(f"Could not open ROOT input: {path}")
        try:
            if source.IsZombie():
                raise OSError(f"Invalid ROOT input: {path}")
            tree = source.Get(TREE_NAME)
            if not tree or not tree.InheritsFrom("TTree"):
                raise ValueError(f"{path}: missing TTree {TREE_NAME}")
            missing = [branch for branch in branches if not tree.GetBranch(branch)]
            if missing:
                raise ValueError(f"{path}: missing branches: {', '.join(missing)}")
            count = int(tree.GetEntries())
            print(f"{path if show_paths else path.name}: {count:,} entries", flush=True)
            if count:
                populated.append(str(path))
                entries += count
        finally:
            source.Close()

    if not populated:
        return None, entries
    return root.RDataFrame(TREE_NAME, populated), entries


def reference_frame(events):
    good = (
        f"({ELECTRON_PT} > 30000) && "
        f"(ROOT::VecOps::abs({ELECTRON_ETA}) < "
        f"static_cast<std::decay_t<decltype({ELECTRON_ETA}[0])>>(2.47)) && "
        f"({TIGHT_ELECTRON} == 1)"
    )
    scale = "0.001f" if events.GetColumnType(MET) in ("float", "Float_t") else "0.001"
    return (
        events.Define("meteff_good_electrons", good)
        .Filter(f"ROOT::VecOps::Sum(meteff_good_electrons) == 1 && {ELECTRON_TRIGGER} == 1")
        .Define("meteff_met_gev", f"{MET} * {scale}")
    )


def book_met_histogram(events, name, weight=None):
    # ROOT overflow represents the final >=600 GeV bin in the CSV.
    edges = array("d", BIN_EDGES[:-1])
    model = (name, "", len(edges) - 1, edges)
    columns = ("meteff_met_gev",) if weight is None else ("meteff_met_gev", weight)
    return events.Histo1D(model, *columns)


def histogram_values(result, *, squared_weights=False):
    histogram = result.GetValue()
    get_value = histogram.GetSumw2().At if squared_weights else histogram.GetBinContent
    return np.array([get_value(i) for i in range(1, histogram.GetNbinsX() + 2)])


def count_events(files, *, return_totals=False):
    events, entries = open_dataframe(files, BRANCHES)
    total = np.zeros(len(BIN_EDGES) - 1, dtype=np.int64)
    passed = np.zeros_like(total)
    reference_entries = 0

    if events is not None:
        reference = reference_frame(events)
        valid = reference.Filter(VALID_MET)
        count = reference.Count()
        total_hist = book_met_histogram(valid, "met_reference")
        passed_hist = book_met_histogram(valid.Filter(f"{MET_TRIGGER} == 1"), "met_passed")
        reference_entries = int(count.GetValue())
        total = histogram_values(total_hist).astype(np.int64)
        passed = histogram_values(passed_hist).astype(np.int64)

    print(f"Scanned: {entries:,} | One-electron reference: {reference_entries:,}")
    print(f"Binned: {total.sum():,} | Invalid MET: {reference_entries - total.sum():,}")
    if return_totals:
        return passed, total, entries, reference_entries
    return passed, total


def wilson_intervals(passed, total):
    """Return ROOT's 95% Wilson limits for populated, unweighted data bins."""
    wilson = load_root().TEfficiency.Wilson
    efficiency = np.full(total.shape, np.nan)
    lower = np.full_like(efficiency, np.nan)
    upper = np.full_like(efficiency, np.nan)
    for i in np.flatnonzero(total > 0):
        n, k = int(total[i]), int(passed[i])
        efficiency[i] = k / n
        lower[i] = min(efficiency[i], wilson(n, k, 0.95, False))
        upper[i] = max(efficiency[i], wilson(n, k, 0.95, True))
    return efficiency, lower, upper


def write_csv(path, passed, total, efficiency, lower, upper):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "met_low_GeV", "met_high_GeV", "met_trigger_pass", "met_trigger_fail",
            "reference_total", "efficiency", "wilson95_low", "wilson95_high",
        ])
        for i, (low_edge, high_edge) in enumerate(zip(BIN_EDGES[:-1], BIN_EDGES[1:])):
            values = [f"{array[i]:.8g}" for array in (efficiency, lower, upper)] if total[i] else [""] * 3
            writer.writerow([
                f"{low_edge:g}", f"{high_edge:g}", passed[i], total[i] - passed[i],
                total[i], *values,
            ])


def read_csv_counts(path):
    """Read the integer event counts for a previously processed sample."""
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))

    edges = [(float(row["met_low_GeV"]), float(row["met_high_GeV"])) for row in rows]
    if edges != list(zip(BIN_EDGES[:-1], BIN_EDGES[1:])):
        raise ValueError("CSV bin edges do not match this analysis.")

    passed = np.array([int(row["met_trigger_pass"]) for row in rows], dtype=np.int64)
    total = np.array([int(row["reference_total"]) for row in rows], dtype=np.int64)
    failed = np.array([int(row["met_trigger_fail"]) for row in rows], dtype=np.int64)
    if np.any(passed < 0) or np.any(failed < 0) or not np.array_equal(total, passed + failed):
        raise ValueError("CSV event counts are inconsistent.")
    return passed, total


def atlas_root():
    """Load PyROOT and configure the ATLAS graphics conventions."""
    ROOT = load_root()
    ROOT.gROOT.SetBatch(True)
    style = ROOT.gStyle
    style.SetOptStat(0)
    style.SetOptTitle(0)
    style.SetCanvasColor(ROOT.kWhite)
    style.SetPadColor(ROOT.kWhite)
    style.SetFrameFillColor(ROOT.kWhite)
    style.SetCanvasBorderMode(0)
    style.SetPadBorderMode(0)
    style.SetFrameBorderMode(0)
    style.SetPadTickX(1)
    style.SetPadTickY(1)
    style.SetTextFont(42)
    style.SetLabelFont(43, "XYZ")
    style.SetTitleFont(43, "XYZ")
    style.SetLabelSize(18, "XYZ")
    style.SetTitleSize(22, "XYZ")
    style.SetLegendBorderSize(0)
    style.SetEndErrorSize(0)
    return ROOT


def write_plot(root, path, dataset, passed, total, efficiency, lower, upper):
    canvas = root.TCanvas("met_trigger_canvas", "", 900, 680)
    efficiency_pad = root.TPad("efficiency_pad", "", 0, 0.40, 1, 1)
    counts_pad = root.TPad("counts_pad", "", 0, 0, 1, 0.40)

    efficiency_pad.SetMargin(0.14, 0.04, 0.025, 0.05)
    counts_pad.SetMargin(0.14, 0.04, 0.27, 0.025)
    efficiency_pad.Draw()
    counts_pad.Draw()

    efficiency_pad.cd()
    frame = efficiency_pad.DrawFrame(float(PLOT_EDGES[0]), -0.035,
                                     float(PLOT_EDGES[-1]), 1.20)
    frame.GetXaxis().SetNdivisions(507, False)
    frame.GetXaxis().SetLabelSize(0)
    frame.GetYaxis().SetNdivisions(506)
    frame.GetYaxis().SetTitle("MET trigger efficiency")
    frame.GetYaxis().SetTitleOffset(1.55)

    unity = root.TLine(float(PLOT_EDGES[0]), 1, float(PLOT_EDGES[-1]), 1)
    unity.SetLineColor(root.kGray + 2)
    unity.SetLineStyle(2)
    unity.Draw()

    populated = np.flatnonzero(total > 0)
    graph = root.TGraphAsymmErrors(len(populated))
    for point, index in enumerate(populated):
        low_edge, high_edge = PLOT_EDGES[index:index + 2]
        center = (low_edge + high_edge) / 2
        half_width = (high_edge - low_edge) / 2
        value = efficiency[index]
        graph.SetPoint(point, float(center), float(value))
        graph.SetPointError(
            point, float(half_width), float(half_width),
            float(value - lower[index]), float(upper[index] - value),
        )
    graph.SetMarkerStyle(20)
    graph.SetMarkerSize(0.85)
    graph.SetMarkerColor(root.kBlack)
    graph.SetLineColor(root.kBlack)
    graph.SetLineWidth(1)
    graph.Draw("PZ SAME")

    heading = root.TLatex()
    heading.SetNDC()
    heading.SetTextFont(42)
    heading.SetTextAlign(13)
    heading.SetTextSize(0.060)
    heading.DrawLatex(0.175, 0.915, "#font[72]{ATLAS} Internal")
    heading.SetTextSize(0.045)
    heading.DrawLatex(0.175, 0.75, dataset)
    heading.SetTextSize(0.039)
    heading.DrawLatex(0.175, 0.68, "Tight 1e reference")

    efficiency_legend = root.TLegend(0.60, 0.045, 0.94, 0.14)
    efficiency_legend.SetFillStyle(0)
    efficiency_legend.SetBorderSize(0)
    efficiency_legend.SetTextFont(42)
    efficiency_legend.SetTextSize(0.040)
    efficiency_legend.AddEntry(graph, "Data (95% Wilson intervals)", "lep")
    efficiency_legend.Draw()
    efficiency_pad.RedrawAxis()

    counts_pad.cd()
    counts_pad.SetLogy()
    reference_hist = root.TH1D("reference_counts", "", len(total), array("d", PLOT_EDGES))
    passed_hist = root.TH1D("passed_counts", "", len(total), array("d", PLOT_EDGES))
    reference_hist.SetDirectory(0)
    passed_hist.SetDirectory(0)
    for index, (reference_count, pass_count) in enumerate(zip(total, passed), 1):
        reference_hist.SetBinContent(index, int(reference_count))
        passed_hist.SetBinContent(index, int(pass_count))

    reference_hist.SetFillColor(root.kGray)
    reference_hist.SetLineColor(root.kGray + 2)
    passed_hist.SetLineColor(root.kRed + 1)
    passed_hist.SetLineWidth(2)
    reference_hist.SetMinimum(0.8)
    reference_hist.SetMaximum(float(total.max()) * 2)

    x_axis = reference_hist.GetXaxis()
    x_axis.SetTitle("E_{T}^{miss} [GeV]")
    x_axis.SetTitleOffset(1.2)
    x_axis.SetNdivisions(507, False)
    x_axis.ChangeLabelByValue(float(PLOT_EDGES[-1]), -1, 0)

    y_axis = reference_hist.GetYaxis()
    y_axis.SetTitle("Events per bin")
    y_axis.SetTitleOffset(1.55)

    reference_hist.Draw("HIST")
    passed_hist.Draw("HIST SAME")

    # The finite display width of the overflow bin is for plotting only.
    overflow_label = root.TLatex()
    overflow_label.SetNDC()
    overflow_label.SetTextFont(43)
    overflow_label.SetTextSize(18)
    overflow_label.SetTextAlign(23)
    overflow_center = (PLOT_EDGES[-2] + PLOT_EDGES[-1]) / 2
    x_ndc = 0.14 + 0.82 * (overflow_center - PLOT_EDGES[0]) / (
        PLOT_EDGES[-1] - PLOT_EDGES[0]
    )
    overflow_label.DrawLatex(float(x_ndc), 0.255, "#geq600")

    counts_legend = root.TLegend(0.59, 0.76, 0.94, 0.93)
    counts_legend.SetFillStyle(0)
    counts_legend.SetBorderSize(0)
    counts_legend.SetTextFont(42)
    counts_legend.SetTextSize(0.061)
    counts_legend.AddEntry(reference_hist, "Electron reference", "f")
    counts_legend.AddEntry(passed_hist, "Also passed MET trigger", "l")
    counts_legend.Draw()
    counts_pad.RedrawAxis()

    canvas.cd()
    canvas.Modified()
    canvas.Update()
    canvas.SaveAs(str(path))
    canvas.Close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", metavar="ROOT_FILE", nargs="*", type=Path)
    parser.add_argument("--from-csv", type=Path, help="Render saved bin counts without rescanning ROOT files")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--label", default="Data", help="Dataset label shown on the plot")
    args = parser.parse_args()

    if bool(args.files) == bool(args.from_csv):
        parser.error("Supply ROOT files or --from-csv.")
    files = [path.resolve() for path in args.files]
    if len(set(files)) != len(files):
        parser.error("Each input file must be listed only once.")
    for path in files:
        if not path.is_file():
            parser.error(f"Input file does not exist: {path}")

    root = atlas_root()
    if args.from_csv:
        passed, total = read_csv_counts(args.from_csv)
    else:
        passed, total = count_events(files)
    if not total.any():
        raise SystemExit("No one-electron reference events with valid MET.")

    efficiency, lower, upper = wilson_intervals(passed, total)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / f"{OUTPUT_STEM}.csv"
    png_path = args.output_dir / f"{OUTPUT_STEM}.png"

    with TemporaryDirectory(dir=args.output_dir) as staging:
        temp_csv = Path(staging) / csv_path.name
        temp_png = Path(staging) / png_path.name
        if not args.from_csv:
            write_csv(temp_csv, passed, total, efficiency, lower, upper)
        write_plot(root, temp_png, args.label, passed, total, efficiency, lower, upper)
        if not args.from_csv:
            temp_csv.replace(csv_path)
        temp_png.replace(png_path)

    print(f"CSV: {(args.from_csv or csv_path).resolve()}")
    print(f"PNG: {png_path.resolve()}")


if __name__ == "__main__":
    main()
