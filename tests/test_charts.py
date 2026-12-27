import pandas as pd
from charts import chart_city_bar, chart_resolution_hist, chart_corr_heatmap
import matplotlib.pyplot as plt


def test_city_bar():
    fig = chart_city_bar(pd.read_csv("data/clean/tickets.csv"))
    try:
        ax = fig.axes[0]
        assert any(c.isdigit() for c in ax.get_title())
        assert ax.get_ylim()[0] == 0
        assert ax.get_legend() is None
        assert len(ax.patches) == 4
    finally:
        plt.close(fig)


def test_histogram():
    fig = chart_resolution_hist(pd.read_csv("data/clean/tickets.csv"))
    try:
        ax = fig.axes[0]
        assert any(c.isdigit() for c in ax.get_title())
        assert len(ax.patches) > 5
    finally:
        plt.close(fig)


def test_heatmap():
    fig = chart_corr_heatmap(pd.read_csv("outputs/subscriber_features.csv"))
    try:
        ax = fig.axes[0]
        assert any(c.isdigit() for c in ax.get_title())
        assert len(ax.collections) > 0
    finally:
        plt.close(fig)
