import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns


def chart_city_bar(tickets):
    cities = ["Bengaluru", "Delhi", "Hyderabad", "Mumbai"]
    means = tickets.groupby("city").resolution_hours.mean().loc[cities].sort_values()
    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
    bars = ax.bar(means.index, means, color=["#14796e"] * 3 + ["#bd511c"])
    ax.bar_label(bars, fmt="%.1f", padding=3)
    ax.set(
        ylim=(0, means.max() * 1.18),
        ylabel="Mean resolution time (hours)",
        title=f"{means.idxmax()} has the longest mean wait at {means.max():.1f} hours",
    )
    return fig


def chart_resolution_hist(tickets):
    x = tickets.resolution_hours.dropna()
    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
    ax.hist(x, bins=35, color="#14796e", edgecolor="white")
    ax.axvline(x.median(), color="#bd511c", label="Median")
    ax.legend()
    ax.set(
        title=f"Half of closed tickets took at most {x.median():.1f} hours",
        xlabel="Resolution time (hours)",
        ylabel="Closed tickets",
    )
    return fig


def chart_corr_heatmap(features):
    corr = features.corr(numeric_only=True)
    fig, ax = plt.subplots(figsize=(12, 9), layout="constrained")
    sns.heatmap(corr, vmin=-1, vmax=1, cmap="vlag", annot=True, fmt=".2f", ax=ax)
    r = corr.loc["usage_change_pct", "churned"]
    ax.set_title(f"Usage change and churn have a correlation of {r:.2f}")
    return fig
