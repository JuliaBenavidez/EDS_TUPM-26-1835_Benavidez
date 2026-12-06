import json
import os
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
import plotly.graph_objects as go

AUTHOR_TAG = "Julia Benavidez (TUPM-26-1835)"

COMMA_NUMERIC_COLS = [
    "% Iron Feed",
    "% Silica Feed",
    "Starch Flow",
    "Amina Flow",
    "Ore Pulp Flow",
    "Ore Pulp pH",
    "Ore Pulp Density",
    "Flotation Column 01 Air Flow",
    "Flotation Column 02 Air Flow",
    "Flotation Column 03 Air Flow",
    "Flotation Column 04 Air Flow",
    "Flotation Column 05 Air Flow",
    "Flotation Column 06 Air Flow",
    "Flotation Column 07 Air Flow",
    "Flotation Column 01 Level",
    "Flotation Column 02 Level",
    "Flotation Column 03 Level",
    "Flotation Column 04 Level",
    "Flotation Column 05 Level",
    "Flotation Column 06 Level",
    "Flotation Column 07 Level",
    "% Iron Concentrate",
    "% Silica Concentrate",
]

REQUIRED_COLS = ["date", "Ore Pulp Flow", "% Silica Concentrate", "% Iron Concentrate"]


def load_dataset(csv_path: str) -> pd.DataFrame:
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Dataset not found at: {csv_path}")
    df = pd.read_csv(csv_path)
    missing_cols = [col for col in REQUIRED_COLS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")
    return df


def standardize_data(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    work = df.copy()
    work["date_parsed"] = pd.to_datetime(work["date"], errors="coerce")
    bad_dates = int(work["date_parsed"].isna().sum())

    conversion_failures = {}
    for col in COMMA_NUMERIC_COLS:
        if col in work.columns:
            before_na = int(work[col].isna().sum())
            cleaned_str = work[col].astype(str).str.replace(",", ".", regex=False).str.strip()
            numeric_series = pd.to_numeric(cleaned_str, errors="coerce")
            after_na = int(numeric_series.isna().sum())
            work[col] = numeric_series
            conversion_failures[col] = max(0, after_na - before_na)

    summary = {
        "raw_rows": int(len(df)),
        "bad_dates": bad_dates,
        "conversion_failures": conversion_failures,
    }
    return work, summary


def apply_unique_filter(
    df: pd.DataFrame,
    start_date: str = "2017-04-01",
    end_date: str = "2017-04-30",
) -> pd.DataFrame:
    valid = df.dropna(subset=["date_parsed"]).copy()
    mask = (valid["date_parsed"] >= pd.to_datetime(start_date)) & (
        valid["date_parsed"] <= pd.to_datetime(f"{end_date} 23:59:59")
    )
    filtered = valid.loc[mask].copy()
    if filtered.empty:
        raise ValueError(f"Unique filter ({start_date} to {end_date}) returned 0 rows.")
    return filtered


def clean_dataset(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    before_rows = int(len(df))
    deduped = df.drop_duplicates().copy()
    duplicates_removed = before_rows - int(len(deduped))

    key_vars = ["Ore Pulp Flow", "% Silica Concentrate", "% Iron Concentrate"]
    cleaned = deduped.dropna(subset=key_vars).copy()
    missing_dropped = int(len(deduped)) - int(len(cleaned))

    if len(cleaned) < 2:
        raise ValueError("Insufficient valid observations after cleaning.")

    # Flag IQR outliers on % Silica Concentrate without silently deleting them
    q1, q3 = np.percentile(cleaned["% Silica Concentrate"].to_numpy(dtype=float), [25, 75])
    iqr = q3 - q1
    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr
    cleaned["silica_iqr_outlier"] = (
        (cleaned["% Silica Concentrate"] < lower_bound)
        | (cleaned["% Silica Concentrate"] > upper_bound)
    )

    summary = {
        "filtered_rows": before_rows,
        "duplicates_removed": duplicates_removed,
        "missing_dropped": missing_dropped,
        "final_rows": int(len(cleaned)),
        "silica_outliers_flagged": int(cleaned["silica_iqr_outlier"].sum()),
        "silica_iqr_bounds": [float(lower_bound), float(upper_bound)],
    }
    return cleaned, summary


def compute_statistics(df: pd.DataFrame, ddof: int = 1) -> dict:
    cols = ["Ore Pulp Flow", "% Silica Concentrate", "% Iron Concentrate"]
    stats_out = {}

    for col in cols:
        arr = df[col].to_numpy(dtype=float)
        n = int(arr.size)
        mean_val = float(np.mean(arr))
        median_val = float(np.median(arr))
        std_val = float(np.std(arr, ddof=ddof)) if n > ddof else float("nan")
        var_val = float(np.var(arr, ddof=ddof)) if n > ddof else float("nan")
        q25, q75 = np.percentile(arr, [25, 75])
        iqr_val = float(q75 - q25)
        skew_val = float(pd.Series(arr).skew()) if n > 2 else float("nan")

        stats_out[col] = {
            "count": n,
            "mean": mean_val,
            "median": median_val,
            "std": std_val,
            "variance": var_val,
            "iqr": iqr_val,
            "skewness": skew_val,
        }

    corr_matrix = df[cols].corr(method="pearson")
    stats_out["correlation_flow_vs_silica"] = float(
        corr_matrix.loc["Ore Pulp Flow", "% Silica Concentrate"]
    )

    midpoint = df["date_parsed"].median()
    group_a = df[df["date_parsed"] <= midpoint]
    group_b = df[df["date_parsed"] > midpoint]
    stats_out["group_comparison"] = {
        "early_period_count": int(len(group_a)),
        "early_period_mean_silica": float(
            np.mean(group_a["% Silica Concentrate"].to_numpy(dtype=float))
        )
        if len(group_a)
        else None,
        "late_period_count": int(len(group_b)),
        "late_period_mean_silica": float(
            np.mean(group_b["% Silica Concentrate"].to_numpy(dtype=float))
        )
        if len(group_b)
        else None,
    }
    return stats_out


def generate_visualizations_and_exports(
    df: pd.DataFrame,
    stats_out: dict,
    clean_summary: dict,
    outputs_dir: str,
) -> dict:
    static_dir = os.path.join(outputs_dir, "static")
    anim_dir = os.path.join(outputs_dir, "animations")
    tables_dir = os.path.join(outputs_dir, "tables")
    os.makedirs(static_dir, exist_ok=True)
    os.makedirs(anim_dir, exist_ok=True)
    os.makedirs(tables_dir, exist_ok=True)

    # 1. Static Graph 1: Histogram of % Silica Concentrate
    fig1, ax1 = plt.subplots(figsize=(7, 4))
    ax1.hist(df["% Silica Concentrate"], bins=30, color="#1f77b4", edgecolor="white")
    ax1.set_title(
        f"{AUTHOR_TAG}\nIND-01: % Silica Concentrate Distribution (Filtered Subset)",
        fontsize=11,
    )
    ax1.set_xlabel("% Silica Concentrate (%)")
    ax1.set_ylabel("Observation Count")
    fig1.tight_layout()
    hist_path = os.path.join(static_dir, "silica_histogram.png")
    fig1.savefig(hist_path, dpi=150)
    plt.close(fig1)

    # 2. Static Graph 2: Boxplot comparing Early vs. Late Period % Silica Concentrate
    midpoint = df["date_parsed"].median()
    early_silica = df.loc[df["date_parsed"] <= midpoint, "% Silica Concentrate"]
    late_silica = df.loc[df["date_parsed"] > midpoint, "% Silica Concentrate"]

    fig2, ax2 = plt.subplots(figsize=(7, 4))
    ax2.boxplot([early_silica, late_silica], tick_labels=["Early Period", "Late Period"])
    ax2.set_title(
        f"{AUTHOR_TAG}\nIND-01: % Silica Concentrate by Period Group",
        fontsize=11,
    )
    ax2.set_ylabel("% Silica Concentrate (%)")
    fig2.tight_layout()
    box_path = os.path.join(static_dir, "silica_period_boxplot.png")
    fig2.savefig(box_path, dpi=150)
    plt.close(fig2)

    # 3. Static Graph 3: Scatter plot of Ore Pulp Flow vs. % Silica Concentrate
    sample_df = df.sample(n=min(5000, len(df)), random_state=42)
    fig3, ax3 = plt.subplots(figsize=(7, 4))
    ax3.scatter(
        sample_df["Ore Pulp Flow"],
        sample_df["% Silica Concentrate"],
        alpha=0.35,
        s=12,
        color="#2ca02c",
    )
    ax3.set_title(
        f"{AUTHOR_TAG}\nIND-01: Ore Pulp Flow vs. % Silica Concentrate (Sampled)",
        fontsize=11,
    )
    ax3.set_xlabel("Ore Pulp Flow (t/h or dataset unit)")
    ax3.set_ylabel("% Silica Concentrate (%)")
    fig3.tight_layout()
    scatter_path = os.path.join(static_dir, "flow_vs_silica_scatter.png")
    fig3.savefig(scatter_path, dpi=150)
    plt.close(fig3)

    # 4. Animation 1 (Plotly HTML with Play/Pause): Daily Mean % Silica Concentrate progression
    daily = (
        df.assign(day=df["date_parsed"].dt.strftime("%Y-%m-%d"))
        .groupby("day", as_index=False)["% Silica Concentrate"]
        .mean()
        .sort_values("day")
    )
    y_min = float(daily["% Silica Concentrate"].min()) * 0.9
    y_max = float(daily["% Silica Concentrate"].max()) * 1.1

    frames = []
    for i in range(1, len(daily) + 1):
        sub = daily.iloc[:i]
        frames.append(
            go.Frame(
                name=daily.iloc[i - 1]["day"],
                data=[
                    go.Scatter(
                        x=sub["day"],
                        y=sub["% Silica Concentrate"],
                        mode="lines+markers",
                    )
                ],
            )
        )

    plotly_fig = go.Figure(
        data=[
            go.Scatter(
                x=[daily.iloc[0]["day"]],
                y=[daily.iloc[0]["% Silica Concentrate"]],
                mode="lines+markers",
            )
        ],
        layout=go.Layout(
            title={
                "text": f"{AUTHOR_TAG}<br>IND-01: Daily Mean % Silica Concentrate Progression",
                "x": 0.5,
                "xanchor": "center",
            },
            xaxis=dict(title="Date", range=[daily["day"].iloc[0], daily["day"].iloc[-1]]),
            yaxis=dict(title="Mean % Silica Concentrate (%)", range=[y_min, y_max]),
            updatemenus=[
                dict(
                    type="buttons",
                    showactive=False,
                    buttons=[
                        dict(
                            label="Play",
                            method="animate",
                            args=[
                                None,
                                {
                                    "frame": {"duration": 250, "redraw": True},
                                    "fromcurrent": True,
                                },
                            ],
                        ),
                        dict(
                            label="Pause",
                            method="animate",
                            args=[
                                [None],
                                {
                                    "frame": {"duration": 0, "redraw": False},
                                    "mode": "immediate",
                                },
                            ],
                        ),
                    ],
                )
            ],
        ),
        frames=frames,
    )
    plotly_html_path = os.path.join(anim_dir, "daily_silica_animation.html")
    plotly_fig.write_html(plotly_html_path, include_plotlyjs="cdn", full_html=True)

    # 5. Animation 2 (Matplotlib HTML JSAnimation with Play/Pause): Rolling % Silica Concentrate
    rolling_series = daily["% Silica Concentrate"].to_numpy(dtype=float)
    labels = daily["day"].tolist()
    fig_anim, ax_anim = plt.subplots(figsize=(7, 4))
    line_anim, = ax_anim.plot([], [], marker="o", color="#1f77b4")
    ax_anim.set_xlim(-0.5, len(labels) - 0.5)
    ax_anim.set_ylim(y_min, y_max)
    ax_anim.set_title(
        f"{AUTHOR_TAG}\nIND-01: Daily Mean % Silica Concentrate Frame Sequence",
        fontsize=11,
    )
    ax_anim.set_xlabel("Day Index")
    ax_anim.set_ylabel("Mean % Silica Concentrate (%)")
    ax_anim.set_xticks(range(0, len(labels), max(1, len(labels) // 6)))
    ax_anim.set_xticklabels(
        [labels[i] for i in range(0, len(labels), max(1, len(labels) // 6))],
        rotation=25,
    )
    fig_anim.tight_layout()

    def init_anim():
        line_anim.set_data([], [])
        return (line_anim,)

    def update_anim(frame_idx):
        x_vals = list(range(frame_idx + 1))
        y_vals = rolling_series[: frame_idx + 1]
        line_anim.set_data(x_vals, y_vals)
        return (line_anim,)

    anim_obj = FuncAnimation(
        fig_anim,
        update_anim,
        frames=len(labels),
        init_func=init_anim,
        blit=True,
        interval=250,
    )
    mpl_html_path = os.path.join(anim_dir, "rolling_silica_animation.html")
    with open(mpl_html_path, "w", encoding="utf-8") as f:
        f.write(anim_obj.to_jshtml())
    plt.close(fig_anim)

    # Export summary table JSON & cleaned preview CSV
    summary_payload = {"cleaning_summary": clean_summary, "statistics": stats_out}
    json_path = os.path.join(tables_dir, "ind01_results.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary_payload, f, indent=2)

    preview_path = os.path.join(tables_dir, "cleaned_preview.csv")
    df.head(50).to_csv(preview_path, index=False)

    return {
        "static_graphs": [
            "silica_histogram.png",
            "silica_period_boxplot.png",
            "flow_vs_silica_scatter.png",
        ],
        "animations": [
            "daily_silica_animation.html",
            "rolling_silica_animation.html",
        ],
        "results_json": json_path,
    }