from contextlib import closing
from datetime import datetime, timedelta
import os
from pathlib import Path
import sqlite3
import subprocess

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Online Retail Insights",
    page_icon="📊",
    layout="wide",
)


def get_db_path() -> Path:
    return Path(os.getenv("DB_PATH", "data/project.db"))


@st.cache_data(ttl=300)
def load_table(table_name: str, db_path_str: str) -> pd.DataFrame:
    db_path = Path(db_path_str)
    if not db_path.exists():
        return pd.DataFrame()
    with closing(sqlite3.connect(db_path)) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if table_name not in tables:
            return pd.DataFrame()
        return pd.read_sql_query(f"SELECT * FROM {table_name}", conn)


def get_crontab_lines() -> list[str]:
    try:
        result = subprocess.run(
            ["crontab", "-l"], capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            return []
        return [
            line.strip()
            for line in result.stdout.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
    except OSError:
        return []


def next_runs_for_expression(expr: str, count: int = 6) -> list[datetime]:
    parts = expr.split()
    if len(parts) < 5:
        return []
    min_f, hour_f, dom_f, mon_f, dow_f = parts[:5]

    def match_field(val: int, field: str, is_dow: bool = False) -> bool:
        if field == "*":
            return True
        for token in field.split(","):
            step = 1
            base = token
            if "/" in token:
                base, step_str = token.split("/", 1)
                step = int(step_str)
            if base == "*":
                start, end = (0, 6) if is_dow else (0, 59)
                if val % step == 0 and start <= val <= end:
                    return True
            elif "-" in base:
                lo, hi = map(int, base.split("-"))
                if lo <= val <= hi and (val - lo) % step == 0:
                    return True
            else:
                if int(base) == val:
                    return True
        return False

    runs: list[datetime] = []
    cursor = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit = cursor + timedelta(days=31)

    while cursor <= limit and len(runs) < count:
        dow_candidates = {cursor.weekday() + 1}
        if cursor.weekday() == 6:
            dow_candidates.add(0)

        if (
            match_field(cursor.month, mon_f)
            and match_field(cursor.day, dom_f)
            and any(match_field(d, dow_f, is_dow=True) for d in dow_candidates)
            and match_field(cursor.hour, hour_f)
            and match_field(cursor.minute, min_f)
        ):
            runs.append(cursor)
        cursor += timedelta(minutes=1)

    return runs


def read_tail(path: Path, max_lines: int = 80, level_filter: str = "ALL") -> str:
    if not path.exists():
        return f"No log file at {path}"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if level_filter != "ALL":
        lines = [line for line in lines if f"[{level_filter}]" in line]
    return "\n".join(lines[-max_lines:]) if lines else f"No matching [{level_filter}] lines."


def render_insights_tab(db_path: Path) -> None:
    country_df = load_table("processed_country_sales", str(db_path))
    monthly_df = load_table("processed_monthly_sales", str(db_path))
    sku_df = load_table("processed_top_skus", str(db_path))
    mr_df = load_table("processed_mr_country_segments", str(db_path))

    if country_df.empty or monthly_df.empty:
        st.warning(
            f"Processed tables not found in `{db_path}`. Run your pipeline first "
            "(`python3 -m src.pipeline`) or verify `DB_PATH`."
        )
        return

    # Sidebar controls (wired directly to all KPIs, charts, and tables)
    st.sidebar.subheader("Filters & Controls")
    countries = ["All"] + sorted(country_df["country"].dropna().astype(str).unique().tolist())
    selected_country = st.sidebar.selectbox("Country", countries, key="sb_country")

    months = ["All"] + sorted(monthly_df["year_month"].dropna().astype(str).unique().tolist())
    selected_month = st.sidebar.selectbox("Month (Trend Focus)", months, key="sb_month")

    metric_choice = st.sidebar.radio(
        "Chart Metric",
        ["Revenue", "Units Sold", "Invoices"],
        horizontal=True,
        key="sb_metric",
    )

    top_n_countries = st.sidebar.slider(
        "Top Countries to chart", min_value=3, max_value=25, value=10, key="sb_top_c"
    )
    top_n_skus = st.sidebar.slider(
        "Top SKUs to show", min_value=3, max_value=30, value=12, key="sb_top_sku"
    )

    # Filter datasets
    filtered_country = (
        country_df.copy()
        if selected_country == "All"
        else country_df[country_df["country"] == selected_country].copy()
    )
    mr_view = (
        mr_df.copy()
        if (mr_df.empty or selected_country == "All")
        else mr_df[mr_df["country"] == selected_country].copy()
    )

    # Map metric choice to column names
    country_metric_col = {
        "Revenue": "valid_gross_revenue",
        "Units Sold": "total_units_sold",
        "Invoices": "unique_invoices",
    }[metric_choice]
    monthly_metric_col = {
        "Revenue": "gross_revenue",
        "Units Sold": "units_sold",
        "Invoices": "invoices_count",
    }[metric_choice]
    sku_metric_col = {
        "Revenue": "gross_revenue",
        "Units Sold": "units_sold",
        "Invoices": "invoices_count",
    }[metric_choice]
    mr_metric_col = {
        "Revenue": "valid_revenue",
        "Units Sold": "valid_units",
        "Invoices": "unique_invoices",
    }[metric_choice]

    # KPI row (reflects country filter)
    total_rev = float(filtered_country["valid_gross_revenue"].sum())
    total_invoices = int(filtered_country["unique_invoices"].sum())
    total_units = int(filtered_country["total_units_sold"].sum())
    aov = total_rev / total_invoices if total_invoices > 0 else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Valid Gross Revenue", f"{total_rev:,.2f}")
    c2.metric("Valid Invoices", f"{total_invoices:,}")
    c3.metric("Valid Units Sold", f"{total_units:,}")
    c4.metric("Avg Order Value", f"{aov:,.2f}")

    st.divider()

    # Row 1: Interactive Monthly Trend + Hover Rule & Segment Donut
    left, right = st.columns((1.65, 1))
    with left:
        title_suffix = f" ({selected_month})" if selected_month != "All" else ""
        st.subheader(f"Monthly {metric_choice} & Active Customers{title_suffix}")
        m_sorted = monthly_df.sort_values("year_month").copy()

        hover_month = alt.selection_point(
            name="hover_month", fields=["year_month"], nearest=True, on="pointermove", empty=False
        )

        base_m = alt.Chart(m_sorted).encode(x=alt.X("year_month:N", title="Month"))
        area_m = base_m.mark_area(opacity=0.35, color="#2E86AB").encode(
            y=alt.Y(f"{monthly_metric_col}:Q", title=metric_choice),
            tooltip=[
                "year_month",
                alt.Tooltip(f"{monthly_metric_col}:Q", title=metric_choice, format=",.2f"),
                alt.Tooltip("active_customers:Q", format=","),
                alt.Tooltip("units_sold:Q", format=","),
            ],
        )
        line_m = base_m.mark_line(color="#2E86AB", strokeWidth=2.5).encode(
            y=alt.Y(f"{monthly_metric_col}:Q")
        )
        cust_m = base_m.mark_line(color="#F18F01", strokeWidth=2, strokeDash=[4, 2]).encode(
            y=alt.Y("active_customers:Q", title="Active Customers")
        )
        layers = [area_m, line_m, cust_m]

        if selected_month != "All":
            m_selected = m_sorted[m_sorted["year_month"] == selected_month]
            if not m_selected.empty:
                highlight_pts = (
                    alt.Chart(m_selected)
                    .mark_circle(size=120, color="#FF4B4B", stroke="#fff", strokeWidth=1.5)
                    .encode(
                        x=alt.X("year_month:N"),
                        y=alt.Y(f"{monthly_metric_col}:Q"),
                        tooltip=[
                            "year_month",
                            alt.Tooltip(f"{monthly_metric_col}:Q", title=metric_choice, format=",.2f"),
                            alt.Tooltip("active_customers:Q", format=","),
                        ],
                    )
                )
                layers.append(highlight_pts)

        rule_m = (
            base_m.mark_rule(color="#888", strokeDash=[2, 2])
            .encode(opacity=alt.condition(hover_month, alt.value(0.8), alt.value(0)))
            .add_params(hover_month)
        )
        layers.append(rule_m)

        st.altair_chart(
            alt.layer(*layers)
            .resolve_scale(y="independent")
            .properties(height=320),
            use_container_width=True,
        )

    with right:
        seg_label = selected_country if selected_country != "All" else "All Countries"
        st.subheader(f"Customer ID Split ({seg_label})")
        if not mr_view.empty and mr_metric_col in mr_view.columns:
            seg_summary = mr_view.groupby("customer_type", as_index=False)[mr_metric_col].sum()
            seg_click = alt.selection_point(fields=["customer_type"])
            donut = (
                alt.Chart(seg_summary)
                .mark_arc(innerRadius=62, outerRadius=115, stroke="#111", strokeWidth=1.5)
                .encode(
                    theta=alt.Theta(f"{mr_metric_col}:Q"),
                    color=alt.Color(
                        "customer_type:N",
                        title="Segment",
                        scale=alt.Scale(scheme="tableau10"),
                    ),
                    opacity=alt.condition(seg_click, alt.value(1.0), alt.value(0.35)),
                    tooltip=[
                        "customer_type",
                        alt.Tooltip(f"{mr_metric_col}:Q", title=metric_choice, format=",.2f"),
                    ],
                )
                .add_params(seg_click)
                .properties(height=320)
            )
            st.altair_chart(donut, use_container_width=True)
        else:
            st.info("Customer ID breakdown data is not available yet.")

    # Row 2: Top Countries (wired to top_n_countries slider) & Stacked Customer ID Coverage
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader(f"Top {top_n_countries} Countries by {metric_choice}")
        top_c = (
            country_df.sort_values(country_metric_col, ascending=False)
            .head(top_n_countries)
            .copy()
        )
        top_c["is_selected"] = top_c["country"].eq(selected_country) if selected_country != "All" else False
        c_bar = (
            alt.Chart(top_c)
            .mark_bar(cornerRadiusEnd=4)
            .encode(
                y=alt.Y("country:N", sort="-x", title=""),
                x=alt.X(f"{country_metric_col}:Q", title=metric_choice),
                color=alt.Color(
                    "is_selected:N",
                    scale=alt.Scale(domain=[True, False], range=["#FF4B4B", "#4C78A8"]),
                    legend=None,
                ),
                tooltip=[
                    "country",
                    alt.Tooltip("valid_gross_revenue:Q", format=",.2f"),
                    alt.Tooltip("unique_invoices:Q", format=","),
                    alt.Tooltip("total_units_sold:Q", format=","),
                ],
            )
            .interactive()
            .properties(height=340)
        )
        st.altair_chart(c_bar, use_container_width=True)

    with col_b:
        st.subheader(f"Customer ID Coverage by Top {top_n_countries} Countries")
        if not mr_df.empty and mr_metric_col in mr_df.columns:
            top_names = (
                mr_df.groupby("country")[mr_metric_col]
                .sum()
                .nlargest(top_n_countries)
                .index.tolist()
            )
            mr_top = mr_df[mr_df["country"].isin(top_names)].copy()
            mr_stacked = (
                alt.Chart(mr_top)
                .mark_bar(cornerRadiusEnd=3)
                .encode(
                    y=alt.Y("country:N", sort="-x", title=""),
                    x=alt.X(f"{mr_metric_col}:Q", title=metric_choice),
                    color=alt.Color("customer_type:N", title="Customer Type"),
                    tooltip=[
                        "country",
                        "customer_type",
                        alt.Tooltip(f"{mr_metric_col}:Q", format=",.2f"),
                        alt.Tooltip("non_positive_impact:Q", format=",.2f"),
                    ],
                )
                .interactive()
                .properties(height=340)
            )
            st.altair_chart(mr_stacked, use_container_width=True)

    # Row 3: Top SKUs (wired to top_n_skus slider)
    if not sku_df.empty:
        st.subheader(f"Top {top_n_skus} Stock Codes")
        sku_search = st.text_input(
            "Filter SKUs by code or description",
            value="",
            placeholder="e.g. 85123A or HEART",
            key="sku_filter",
        ).strip().lower()

        sku_filtered = sku_df.copy()
        if sku_search:
            mask = (
                sku_filtered["stock_code"].astype(str).str.lower().str.contains(sku_search, na=False)
                | sku_filtered["sample_description"].astype(str).str.lower().str.contains(sku_search, na=False)
            )
            sku_filtered = sku_filtered[mask]

        top_skus = sku_filtered.sort_values(sku_metric_col, ascending=False).head(top_n_skus)

        if top_skus.empty:
            st.info("No stock codes match your search filter.")
        else:
            s_left, s_right = st.columns(2)
            with s_left:
                sku_bar = (
                    alt.Chart(top_skus)
                    .mark_bar(color="#4C78A8", cornerRadiusEnd=4)
                    .encode(
                        y=alt.Y("stock_code:N", sort="-x", title="Stock Code"),
                        x=alt.X(f"{sku_metric_col}:Q", title=metric_choice),
                        tooltip=[
                            "stock_code",
                            "sample_description",
                            alt.Tooltip("gross_revenue:Q", format=",.2f"),
                            alt.Tooltip("units_sold:Q", format=","),
                        ],
                    )
                    .interactive()
                    .properties(height=340)
                )
                st.altair_chart(sku_bar, use_container_width=True)
            with s_right:
                sku_scatter = (
                    alt.Chart(top_skus)
                    .mark_circle(opacity=0.85, stroke="#fff", strokeWidth=0.6)
                    .encode(
                        x=alt.X("units_sold:Q", title="Units Sold"),
                        y=alt.Y("gross_revenue:Q", title="Gross Revenue"),
                        size=alt.Size("invoices_count:Q", title="Invoices", scale=alt.Scale(range=[80, 900])),
                        color=alt.Color("stock_code:N", legend=None),
                        tooltip=[
                            "stock_code",
                            "sample_description",
                            alt.Tooltip("units_sold:Q", format=","),
                            alt.Tooltip("gross_revenue:Q", format=",.2f"),
                            alt.Tooltip("invoices_count:Q", format=","),
                        ],
                    )
                    .interactive()
                    .properties(height=340)
                )
                st.altair_chart(sku_scatter, use_container_width=True)

    # Tables + CSV Export
    st.divider()
    st.subheader("Data Tables & Exports")
    t1, t2, t3 = st.tabs(["Country Summary", "Top Stock Codes", "Customer ID Breakdown"])
    with t1:
        st.dataframe(
            filtered_country.sort_values(country_metric_col, ascending=False),
            use_container_width=True,
            hide_index=True,
        )
        st.download_button(
            "Download Country Summary CSV",
            filtered_country.to_csv(index=False).encode("utf-8"),
            file_name="country_sales.csv",
            mime="text/csv",
        )
    with t2:
        if not sku_df.empty:
            st.dataframe(
                sku_filtered.sort_values(sku_metric_col, ascending=False).head(top_n_skus),
                use_container_width=True,
                hide_index=True,
            )
            st.download_button(
                "Download Filtered SKUs CSV",
                sku_filtered.to_csv(index=False).encode("utf-8"),
                file_name="top_skus.csv",
                mime="text/csv",
            )
    with t3:
        if not mr_view.empty:
            st.dataframe(mr_view, use_container_width=True, hide_index=True)
            st.download_button(
                "Download Customer ID Breakdown CSV",
                mr_view.to_csv(index=False).encode("utf-8"),
                file_name="customer_id_breakdown.csv",
                mime="text/csv",
            )


def render_schedule_tab() -> None:
    st.subheader("Cron Schedule & Logs")
    cron_lines = get_crontab_lines()

    if not cron_lines:
        st.info("No active user `crontab` entries detected.")
        expr = st.text_input("Preview cron expression", value="0 7 * * 1-5")
        exprs = [expr.strip()] if expr.strip() else []
    else:
        for line in cron_lines:
            st.code(line, language="bash")
        exprs = [" ".join(line.split()[:5]) for line in cron_lines]

    rows = []
    for idx, expr in enumerate(exprs, start=1):
        for dt in next_runs_for_expression(expr, count=6):
            rows.append({
                "Job #": idx,
                "Cron": expr,
                "Next Run": dt.strftime("%Y-%m-%d %H:%M"),
                "Day": dt.strftime("%A"),
            })

    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    level_filter = st.radio(
        "Filter log level",
        ["ALL", "INFO", "ERROR"],
        horizontal=True,
    )
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**`logs/pipeline.log`**")
        st.code(read_tail(Path("logs/pipeline.log"), level_filter=level_filter), language="log")
    with col2:
        st.markdown("**`logs/cron.log`**")
        st.code(read_tail(Path("logs/cron.log"), level_filter=level_filter), language="log")


def main() -> None:
    st.title("Online Retail Pipeline & Insights")
    db_path = get_db_path()
    st.sidebar.caption(f"Database: `{db_path}`")

    if st.sidebar.button("Refresh cached data"):
        st.cache_data.clear()
        st.rerun()

    tab_insights, tab_schedule = st.tabs(["Retail Insights", "Cron Schedule & Logs"])
    with tab_insights:
        render_insights_tab(db_path)
    with tab_schedule:
        render_schedule_tab()


if __name__ == "__main__":
    main()
