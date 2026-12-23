#!/usr/bin/env python3
"""Compare 2022 data with the MC23a W to e-nu BFilter pilot (DSID 700777)."""

import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import plot_met_trigger_efficiency as data

SAMPLE = ("700777", "mc23a", "fullsim")
GENERATOR = "generatorWeight_NOSYS"
PILEUP = "PileupWeight_NOSYS"
ELECTRON_SF = "el_effSF_TightLH_Tight_VarRad_NOSYS"
N_BINS = len(data.BIN_EDGES) - 1
Z95 = 1.959963984540054


def pilot_inputs(directory):
    rows = (directory / "filelist.txt").read_text(encoding="utf-8").splitlines()
    files = set()
    for line in rows:
        fields = line.split(maxsplit=3)
        if len(fields) == 4 and tuple(fields[:3]) == SAMPLE:
            files.add(Path(fields[3]).resolve(strict=True))
    if not files:
        raise ValueError(f"No filelist entries for {SAMPLE}")

    lines = (directory / "sum_of_weights.txt").read_text(encoding="utf-8").splitlines()
    weights = []
    for line in lines:
        fields = line.split()
        if tuple(fields[:4]) == (*SAMPLE, "NOSYS"):
            weights.append(float(fields[4]))
    if len(weights) != 1 or not np.isfinite(weights[0]) or weights[0] == 0:
        raise ValueError(f"Expected one finite, nonzero nominal sum of weights for {SAMPLE}.")
    return sorted(files), weights[0]


def scan(files, *, return_totals=False):
    # Row 0 is MET-trigger fail and row 1 is MET-trigger pass.
    branches = [*data.BRANCHES, GENERATOR, PILEUP, ELECTRON_SF]
    events, scanned = data.open_dataframe(files, branches, show_paths=True)
    if events is None:
        if return_totals:
            shape = (2, N_BINS)
            return np.zeros(shape, dtype=np.int64), np.zeros(shape), np.zeros(shape), {
                "scanned": 0, "generator_sumw": 0.0,
            }
        raise ValueError("The input ntuples contain no MC entries.")

    events = events.Define("meteff_generator_weight", f"static_cast<double>({GENERATOR})")
    generator_sum = events.Sum("meteff_generator_weight")
    bad_generator = events.Filter("!std::isfinite(meteff_generator_weight)").Count()

    reference = data.reference_frame(events)
    reference_count = reference.Count()
    flag = data.MET_TRIGGER
    bad_flags = reference.Filter(f"{flag} != 0 && {flag} != 1").Count()

    alignment = f"{ELECTRON_SF}.size() == meteff_good_electrons.size()"
    bad_alignment = reference.Filter(f"!({alignment})").Count()
    aligned = reference.Filter(alignment).Define(
        "meteff_electron_sf", f"{ELECTRON_SF}[meteff_good_electrons][0]"
    )
    corrections = (
        "std::isfinite(meteff_electron_sf) && meteff_electron_sf >= 0 && "
        f"std::isfinite({PILEUP}) && {PILEUP} >= 0"
    )
    bad_corrections = aligned.Filter(f"!({corrections})").Count()
    weighted = aligned.Filter(corrections).Filter(data.VALID_MET).Define(
        "meteff_weight", f"meteff_generator_weight * {PILEUP} * meteff_electron_sf"
    )
    negative_weights = weighted.Filter("meteff_weight < 0").Count()
    fail_pass = [weighted.Filter(f"{flag} == {decision}") for decision in (0, 1)]
    count_hists = [
        data.book_met_histogram(sample, f"mc_count_{decision}")
        for decision, sample in enumerate(fail_pass)
    ]
    weight_hists = [
        data.book_met_histogram(sample, f"mc_weight_{decision}", "meteff_weight")
        for decision, sample in enumerate(fail_pass)
    ]

    # Retrieve results only after booking all actions on the common graph.
    reference_events = int(reference_count.GetValue())
    if bad_flags.GetValue():
        raise ValueError("The MC reference sample has MET-trigger flags outside 0/1.")
    if bad_alignment.GetValue():
        raise ValueError("MC electron scale factors do not align with selected electrons.")
    if bad_generator.GetValue() or bad_corrections.GetValue():
        raise ValueError("Invalid MC generator, pileup, or electron weight.")

    counts = np.array([data.histogram_values(hist) for hist in count_hists], dtype=np.int64)
    sumw = np.array([data.histogram_values(hist) for hist in weight_hists])
    sumw2 = np.array([
        data.histogram_values(hist, squared_weights=True) for hist in weight_hists
    ])
    print(f"Scanned: {scanned:,} | Reference: {reference_events:,} | Binned: {counts.sum():,}")
    print(f"MC MET passes: {counts[1].sum():,} | Negative binned weights: {negative_weights.GetValue():,}")
    observed_sumw = float(generator_sum.GetValue())
    if not np.isfinite(observed_sumw):
        raise ValueError("The sum of MC generator weights is nonfinite.")
    print(f"Generator sum over the listed ntuple entries: {observed_sumw:.12g}")
    if return_totals:
        return counts, sumw, sumw2, {"scanned": scanned, "generator_sumw": observed_sumw}
    return counts, sumw, sumw2


def mc_efficiency(sumw, sumw2):
    fail, passed = sumw
    total = passed + fail
    measured = total > 0
    efficiency = np.full(total.shape, np.nan)
    error = np.full_like(efficiency, np.nan)
    p = passed[measured] / total[measured]
    efficiency[measured] = p
    # Pass and fail are disjoint. The same pass events contribute to the total.
    error[measured] = np.sqrt(
        (1 - p)**2 * sumw2[1, measured] + p**2 * sumw2[0, measured]
    ) / total[measured]
    return efficiency, error


def write_csv(path, counts, sumw, sumw2, mc, mc_error, data_stats):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "met_low_GeV", "met_high_GeV", "mc_pass_events", "mc_fail_events",
            "mc_pass_sumw", "mc_fail_sumw", "mc_pass_sumw2", "mc_fail_sumw2",
            "mc_efficiency", "mc_stat_error", "data_efficiency",
            "data_wilson95_low", "data_wilson95_high",
        ])
        for index, (low, high) in enumerate(zip(data.BIN_EDGES[:-1], data.BIN_EDGES[1:])):
            row = [low, high, counts[1, index], counts[0, index],
                   sumw[1, index], sumw[0, index], sumw2[1, index], sumw2[0, index],
                   mc[index], mc_error[index], *(values[index] for values in data_stats)]
            writer.writerow("" if np.isnan(value) else value for value in row)


def scale_factors(mc, mc_error, data_stats):
    """Return the ratio and its approximate 95% statistical error bars."""
    observed, lower, upper = data_stats
    valid = (
        np.isfinite(mc) & (mc > 0) & (mc <= 1) & np.isfinite(mc_error)
        & np.isfinite(observed) & np.isfinite(lower) & np.isfinite(upper)
    )
    ratio = np.full(observed.shape, np.nan)
    error_low = np.full_like(ratio, np.nan)
    error_high = np.full_like(ratio, np.nan)
    ratio[valid] = observed[valid] / mc[valid]
    # Data and MC are independent. Propagate the lower and upper data errors separately.
    mc_term = ratio[valid] * Z95 * mc_error[valid] / mc[valid]
    error_low[valid] = np.hypot((observed[valid] - lower[valid]) / mc[valid], mc_term)
    error_high[valid] = np.hypot((upper[valid] - observed[valid]) / mc[valid], mc_term)
    return ratio, error_low, error_high


def make_graph(root, values, err_low, err_high, color, marker):
    valid = np.isfinite(values) & np.isfinite(err_low) & np.isfinite(err_high)
    indices = np.flatnonzero(valid)
    graph = root.TGraphAsymmErrors(len(indices))
    for point, i in enumerate(indices):
        low, high = data.PLOT_EDGES[i:i + 2]
        graph.SetPoint(point, float((low + high) / 2), float(values[i]))
        width = float((high - low) / 2)
        graph.SetPointError(point, width, width, float(err_low[i]), float(err_high[i]))
    graph.SetMarkerStyle(marker)
    graph.SetMarkerSize(1.0)
    graph.SetMarkerColor(color)
    graph.SetLineColor(color)
    graph.SetLineWidth(2)
    return graph


def write_plot(path, mc, mc_error, data_stats, *, mc_label="MC23a W#rightarrowe#nu BFilter"):
    root = data.atlas_root()
    canvas = root.TCanvas("mc_efficiency_canvas", "", 970, 900)
    top = root.TPad("efficiency_panel", "", 0, 0.38, 1, 1)
    bottom = root.TPad("scale_factor_panel", "", 0, 0, 1, 0.38)
    top.SetMargin(0.13, 0.035, 0.015, 0.027)
    bottom.SetMargin(0.13, 0.035, 0.26, 0.025)
    top.Draw()
    bottom.Draw()
    x_max = float(data.PLOT_EDGES[-1])

    top.cd()
    frame = top.DrawFrame(0, 0, x_max, 1.5)
    frame.GetXaxis().SetNdivisions(507, False)
    frame.GetXaxis().SetLabelSize(0)
    frame.GetYaxis().SetTitle("Efficiency (OR of MET triggers)")
    frame.GetYaxis().SetTitleSize(28)
    frame.GetYaxis().SetTitleOffset(1.65)
    frame.GetYaxis().SetNdivisions(507)

    efficiency_unity = root.TLine(0, 1, x_max, 1)
    efficiency_unity.SetLineStyle(3)
    efficiency_unity.SetLineColor(root.kGray + 2)
    efficiency_unity.Draw()
    observed, lower, upper = data_stats
    data_graph = make_graph(root, observed, observed - lower, upper - observed, root.kBlack, 20)
    physical_mc = np.where((mc >= 0) & (mc <= 1), mc, np.nan)
    orange = root.kOrange + 7
    mc_graph = make_graph(root, physical_mc, Z95 * mc_error, Z95 * mc_error, orange, 21)
    data_graph.Draw("PZ SAME")
    mc_graph.Draw("PZ SAME")

    heading = root.TLatex()
    heading.SetNDC()
    heading.SetTextAlign(13)
    heading.SetTextFont(42)
    heading.SetTextSize(0.055)
    heading.DrawLatex(0.155, 0.923, "#font[72]{ATLAS} Internal")
    heading.SetTextSize(0.036)
    heading.DrawLatex(0.155, 0.79, "#sqrt{s} = 13.6 TeV")
    heading.DrawLatex(0.155, 0.738, "Tight single-electron reference")

    legend = root.TLegend(0.585, 0.815, 0.95, 0.946)
    legend.SetBorderSize(0)
    legend.SetFillStyle(0)
    legend.SetTextFont(42)
    legend.SetTextSize(0.038)
    legend.AddEntry(data_graph, "Data 2022", "lep")
    legend.AddEntry(mc_graph, mc_label, "lep")
    legend.Draw()
    top.RedrawAxis()

    bottom.cd()
    ratio, low, high = scale_factors(mc, mc_error, data_stats)
    finite = np.isfinite(ratio) & np.isfinite(low) & np.isfinite(high)
    y_min = max(0.0, min(0.6, float(np.min((ratio - low)[finite], initial=0.64)) - 0.04))
    y_max = max(1.4, float(np.max((ratio + high)[finite], initial=1.0)) + 0.10)
    ratio_frame = bottom.DrawFrame(0, y_min, x_max, y_max)
    x_axis = ratio_frame.GetXaxis()
    x_axis.SetTitle("E_{T}^{miss, clean} [GeV]")
    x_axis.SetTitleSize(28)
    x_axis.SetTitleOffset(1.05)
    x_axis.SetNdivisions(507, False)
    x_axis.ChangeLabelByValue(x_max, -1, -1, -1, -1, -1, "#geq600")
    ratio_frame.GetYaxis().SetTitle("SF (Data / MC)")
    ratio_frame.GetYaxis().SetTitleSize(24)
    ratio_frame.GetYaxis().SetTitleOffset(1.8)
    ratio_frame.GetYaxis().SetNdivisions(505)

    ratio_unity = root.TLine(0, 1, x_max, 1)
    ratio_unity.SetLineStyle(2)
    ratio_unity.SetLineColor(root.kGray + 2)
    ratio_unity.Draw()
    ratio_graph = make_graph(root, ratio, low, high, root.kBlack, 20)
    ratio_graph.Draw("PZ SAME")

    bottom.RedrawAxis()
    canvas.SaveAs(str(path))
    canvas.Close()


def replot_csv(mc_csv, data_csv, output, label):
    with mc_csv.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    edges = [(float(row["met_low_GeV"]), float(row["met_high_GeV"])) for row in rows]
    if edges != list(zip(data.BIN_EDGES[:-1], data.BIN_EDGES[1:])):
        raise ValueError("MC CSV bin edges do not match this analysis.")
    sumw, sumw2 = [
        np.array([[float(row[f"mc_{decision}_{field}"]) for row in rows]
                  for decision in ("fail", "pass")])
        for field in ("sumw", "sumw2")
    ]
    if not np.all(np.isfinite(sumw)) or not np.all(np.isfinite(sumw2)) or np.any(sumw2 < 0):
        raise ValueError("Invalid histogram weights in the MC CSV.")
    data_stats = data.wilson_intervals(*data.read_csv_counts(data_csv))
    mc, mc_error = mc_efficiency(sumw, sumw2)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_plot(output, mc, mc_error, data_stats, mc_label=label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mc-dir", required=True, type=Path)
    parser.add_argument("--data-csv", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()

    files, nominal_sumw = pilot_inputs(args.mc_dir)
    data_stats = data.wilson_intervals(*data.read_csv_counts(args.data_csv))
    print(f"DSID {SAMPLE[0]}: {len(files)} files | nominal metadata sumw: {nominal_sumw:.12g}")
    counts, sumw, sumw2 = scan(files)
    mc, mc_error = mc_efficiency(sumw, sumw2)
    if not np.any(np.isfinite(mc)):
        raise ValueError("The pilot has no bins with a positive total MC weight.")

    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    stem = "met_trigger_efficiency_mc23a_700777_pilot"
    with TemporaryDirectory(dir=output) as staging:
        csv_path = Path(staging) / f"{stem}.csv"
        png_path = Path(staging) / f"{stem}.png"
        write_csv(csv_path, counts, sumw, sumw2, mc, mc_error, data_stats)
        csv_path.replace(output / csv_path.name)
        write_plot(png_path, mc, mc_error, data_stats)
        png_path.replace(output / png_path.name)
    print(f"Pilot CSV and PNG: {output}")


if __name__ == "__main__":
    main()
