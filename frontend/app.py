import os
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
from io import BytesIO

API_URL = os.environ.get("API_URL", "http://api:8000")
API_KEY = os.environ.get("API_KEY")
CLOUDBEAVER_URL = os.environ.get("CLOUDBEAVER_URL", "")

st.set_page_config(page_title="MOEX Bond Screener", page_icon="📊", layout="wide")


ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH", "")


def check_auth():
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if st.session_state.authenticated:
        return True
    st.markdown("## 🔐 Вход в MOEX Bond Screener")
    with st.form("login_form"):
        username = st.text_input("Логин")
        password = st.text_input("Пароль", type="password")
        submitted = st.form_submit_button("Войти")
        if submitted:
            if not ADMIN_PASSWORD_HASH:
                st.error("Authentication not configured (ADMIN_PASSWORD_HASH not set)")
                return False
            import bcrypt
            if username == ADMIN_USERNAME and bcrypt.checkpw(password.encode(), ADMIN_PASSWORD_HASH.encode()):
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("Неверный логин или пароль")
    return False


if not check_auth():
    st.stop()


def _api_headers():
    headers = {}
    if API_KEY:
        headers["X-API-Key"] = API_KEY
    return headers


def api_get(path, params=None):
    try:
        r = requests.get(f"{API_URL}{path}", params=params, timeout=30, headers=_api_headers())
        r.raise_for_status()
        return r.json()
    except Exception as e:
        st.error(f"API error: {e}")
        return None


@st.cache_data(ttl=120)
def fetch_filter_options():
    data = api_get("/api/filters")
    if data:
        return data
    return {"bond_types": [], "issuer_types": [], "currencies": [], "ratings": []}


filter_options = fetch_filter_options()


def api_post(path, params=None):
    try:
        r = requests.post(f"{API_URL}{path}", params=params, timeout=300, headers=_api_headers())
        r.raise_for_status()
        return r.json()
    except Exception as e:
        st.error(f"API error: {e}")
        return None


st.title("📊 MOEX Bond Screener")

tab_search, tab_history, tab_aggregates, tab_export, tab_manage, tab_db = st.tabs([
    "🔍 Поиск облигаций", "📈 История торгов", "📊 Агрегированные итоги", "💾 Выгрузка", "⚙️ Управление", "🗄️ База данных"
])

with tab_search:
    st.subheader("Фильтры поиска")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        q = st.text_input("Поиск (SECID/название/ISIN)", key="search_q")
        issuer_type = st.selectbox("Тип эмитента", [""] + filter_options["issuer_types"], key="issuer_type")
        currency = st.selectbox("Валюта", [""] + filter_options["currencies"], key="currency")
    with col2:
        bond_type = st.selectbox("Вид облигации", [""] + filter_options["bond_types"], key="bond_type")
        listing = st.selectbox("Листинг", [0, 1, 2, 3], format_func=lambda x: "Все" if x == 0 else str(x), key="listing")
        rating = st.selectbox("Рейтинг", [""] + filter_options["ratings"], key="rating")
    with col3:
        coupon_min = st.number_input("Купон % мин", value=None, min_value=0.0, max_value=50.0, step=0.5, key="coupon_min")
        coupon_max = st.number_input("Купон % макс", value=None, min_value=0.0, max_value=50.0, step=0.5, key="coupon_max")
        duration_min = st.number_input("Дюрация мин", value=None, min_value=0.0, step=10.0, key="dur_min")
        duration_max = st.number_input("Дюрация макс", value=None, min_value=0.0, step=10.0, key="dur_max")
    with col4:
        yield_min = st.number_input("YTM % мин", value=None, min_value=-5.0, max_value=50.0, step=0.5, key="y_min")
        yield_max = st.number_input("YTM % макс", value=None, min_value=-5.0, max_value=50.0, step=0.5, key="y_max")
        mat_from = st.date_input("Погашение от", value=None, key="mat_from")
        mat_till = st.date_input("Погашение до", value=None, key="mat_till")

    col_extra1, col_extra2 = st.columns(2)
    with col_extra1:
        is_qualified = st.selectbox("Квалифицированным инвесторам", ["Все", "Да", "Нет"], key="is_qualified")
    with col_extra2:
        hasdefault_filter = st.selectbox("Дефолт", ["Все", "Да", "Нет"], key="hasdefault_filter")

    if st.button("🔍 Найти", key="btn_search"):
        params = {"limit": 200}
        if q:
            params["q"] = q
        if issuer_type:
            params["issuer_type"] = issuer_type
        if currency:
            params["currency"] = currency
        if bond_type:
            params["bond_type"] = bond_type
        if listing and listing > 0:
            params["listing_level"] = listing
        if rating:
            params["rating"] = rating
        if coupon_min is not None:
            params["coupon_percent_min"] = coupon_min
        if coupon_max is not None:
            params["coupon_percent_max"] = coupon_max
        if yield_min is not None:
            params["yield_min"] = yield_min
        if yield_max is not None:
            params["yield_max"] = yield_max
        if duration_min is not None:
            params["duration_min"] = duration_min
        if duration_max is not None:
            params["duration_max"] = duration_max
        if mat_from:
            params["matdate_from"] = mat_from.isoformat()
        if mat_till:
            params["matdate_till"] = mat_till.isoformat()
        if is_qualified == "Да":
            params["is_qualified"] = True
        elif is_qualified == "Нет":
            params["is_qualified"] = False
        if hasdefault_filter == "Да":
            params["hasdefault"] = True
        elif hasdefault_filter == "Нет":
            params["hasdefault"] = False

        data = api_get("/api/bonds", params)
        if data and data.get("results"):
            df = pd.DataFrame(data["results"])
            st.success(f"Найдено: {data['total']} облигаций")
            display_cols = [
                "secid", "shortname", "issuer_type", "bond_type", "rating",
                "coupon_percent", "coupon_value", "yield_close", "effective_yield",
                "duration", "close_price", "nkD", "facevalue", "currency",
                "matdate", "daystoredemption", "zspread_bp", "gspread_bp",
                "is_qualified", "hasdefault",
            ]
            existing_cols = [c for c in display_cols if c in df.columns]
            st.dataframe(df[existing_cols], use_container_width=True, hide_index=True)
            st.session_state["search_results"] = data["results"]
        else:
            st.warning("Ничего не найдено")

with tab_history:
    st.subheader("Исторические данные по облигации")
    secid_input = st.text_input("SECID облигации (например SU26247RMFS5)", key="hist_secid")
    col_h1, col_h2 = st.columns(2)
    with col_h1:
        hist_from = st.date_input("Дата начала", value=None, key="hist_from")
    with col_h2:
        hist_till = st.date_input("Дата окончания", value=None, key="hist_till")

    if secid_input and st.button("📈 Загрузить историю", key="btn_hist"):
        params = {}
        if hist_from:
            params["from_date"] = hist_from.isoformat()
        if hist_till:
            params["till_date"] = hist_till.isoformat()
        data = api_get(f"/api/history/{secid_input}", params)
        if data and data.get("results"):
            df = pd.DataFrame(data["results"])
            st.dataframe(df, use_container_width=True, hide_index=True)

            df_chart = df.copy()
            if not df_chart.empty:
                fig = go.Figure()
                if "yield_close" in df_chart.columns and df_chart["yield_close"].notna().any():
                    fig.add_trace(go.Scatter(
                        x=df_chart["trade_date"], y=df_chart["yield_close"],
                        name="Доходность %", yaxis="y",
                    ))
                if "close" in df_chart.columns and df_chart["close"].notna().any():
                    fig.add_trace(go.Scatter(
                        x=df_chart["trade_date"], y=df_chart["close"],
                        name="Цена %", yaxis="y2",
                    ))
                if "volume" in df_chart.columns and df_chart["volume"].notna().any():
                    fig.add_trace(go.Bar(
                        x=df_chart["trade_date"], y=df_chart["volume"],
                        name="Объём", yaxis="y3", opacity=0.3,
                    ))
                fig.update_layout(
                    title=f"{secid_input}: Доходность, Цена, Объём",
                    xaxis_title="Дата",
                    yaxis=dict(title="Доходность %"),
                    yaxis2=dict(title="Цена %", overlaying="y", side="right"),
                    height=500,
                    hovermode="x unified",
                )
                st.plotly_chart(fig, use_container_width=True)

            analytics_data = api_get(f"/api/analytics/{secid_input}")
            if analytics_data and analytics_data.get("analytics"):
                a = analytics_data["analytics"]
                st.markdown("**Аналитика (текущая):**")
                a_cols = st.columns(5)
                a_cols[0].metric("Эфф. доходность", f"{a.get('effective_yield', '-')}" if a.get('effective_yield') else "-")
                a_cols[1].metric("Z-spread (б.п.)", f"{a.get('zspread_bp', '-')}" if a.get('zspread_bp') else "-")
                a_cols[2].metric("G-spread (б.п.)", f"{a.get('gspread_bp', '-')}" if a.get('gspread_bp') else "-")
                a_cols[3].metric("BEI", f"{a.get('bei', '-')}" if a.get('bei') else "-")
                a_cols[4].metric("Ставка ЦБ", f"{a.get('cbr_rate', '-')}" if a.get('cbr_rate') else "-")
        else:
            st.warning("Нет данных")

with tab_aggregates:
    st.subheader("Агрегированные итоги торгов")
    col_a1, col_a2, col_a3 = st.columns(3)
    with col_a1:
        agg_board = st.selectbox("Борд", ["Все", "TQOB", "TQCB", "TQRD", "TQOD"], key="agg_board")
    with col_a2:
        agg_from = st.date_input("Дата начала", value=None, key="agg_from")
    with col_a3:
        agg_till = st.date_input("Дата окончания", value=None, key="agg_till")

    if st.button("📊 Загрузить итоги", key="btn_agg"):
        params = {}
        if agg_board != "Все":
            params["boardid"] = agg_board
        if agg_from:
            params["from_date"] = agg_from.isoformat()
        if agg_till:
            params["till_date"] = agg_till.isoformat()
        data = api_get("/api/aggregates", params)
        if data and data.get("results"):
            df = pd.DataFrame(data["results"])
            st.dataframe(df, use_container_width=True, hide_index=True)
            if not df.empty and "avg_yield" in df.columns:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=df["trade_date"], y=df["avg_yield"], name="Средняя доходность"))
                if "total_volume" in df.columns and df["total_volume"].notna().any():
                    fig.add_trace(go.Scatter(x=df["trade_date"], y=df["total_volume"], name="Объём", yaxis="y2"))
                fig.update_layout(
                    title="Агрегированные итоги",
                    yaxis=dict(title="Доходность %"),
                    yaxis2=dict(title="Объём", overlaying="y", side="right"),
                    height=400,
                )
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("Нет данных")

with tab_export:
    st.subheader("Выгрузка данных")
    col_e1, col_e2 = st.columns(2)
    with col_e1:
        exp_format = st.radio("Формат", ["csv", "xlsx"], key="exp_format")
        exp_issuer = st.selectbox("Тип эмитента", [""] + filter_options["issuer_types"], key="exp_issuer")
        exp_currency = st.selectbox("Валюта", [""] + filter_options["currencies"], key="exp_currency")
    with col_e2:
        exp_from = st.date_input("Период от", value=None, key="exp_from")
        exp_till = st.date_input("Период до", value=None, key="exp_till")
        exp_bond_type = st.selectbox("Вид облигации", [""] + filter_options["bond_types"], key="exp_bond_type")

    if st.button("💾 Выгрузить", key="btn_export"):
        params = {"format": exp_format}
        if exp_issuer:
            params["issuer_type"] = exp_issuer
        if exp_currency:
            params["currency"] = exp_currency
        if exp_bond_type:
            params["bond_type"] = exp_bond_type
        if exp_from:
            params["from_date"] = exp_from.isoformat()
        if exp_till:
            params["till_date"] = exp_till.isoformat()
        try:
            r = requests.get(f"{API_URL}/api/export", params=params, timeout=60, headers=_api_headers())
            r.raise_for_status()
            mime = "text/csv" if exp_format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ext = "csv" if exp_format == "csv" else "xlsx"
            st.download_button(
                label=f"Скачать .{ext}",
                data=r.content,
                file_name=f"bonds_export.{ext}",
                mime=mime,
            )
        except Exception as e:
            st.error(f"Export error: {e}")

with tab_manage:
    st.subheader("⚙️ Управление данными")

    status_data = api_get("/api/collector/status")
    if status_data:
        running = status_data.get("running", False)
        task = status_data.get("task", "")
        progress = status_data.get("progress", "")
        last_err = status_data.get("last_error")
        db_stats = status_data.get("db_stats", {})

        if running:
            st.warning(f"⏳ Задача **{task}** выполняется: {progress}")
        else:
            st.success("✅ Нет активных задач")

        if last_err:
            st.error(f"Последняя ошибка: {last_err}")

        st.markdown(f"**Статистика БД:**")
        st.markdown(f"- Облигаций: **{db_stats.get('bonds', 0)}**")
        st.markdown(f"- Строк истории: **{db_stats.get('history_rows', 0):,}**")
        st.markdown(f"- Период истории: **{db_stats.get('history_from', '?')}** — **{db_stats.get('history_till', '?')}**")
        st.markdown(f"- Строк агрегатов: **{db_stats.get('aggregates_rows', 0):,}**")
        st.markdown(f"- Строк аналитики: **{db_stats.get('analytics_rows', 0):,}**")
        st.markdown(f"- Облигаций с рейтингом: **{db_stats.get('rated_bonds', 0)}**")

    st.markdown("---")

    col_m1, col_m2 = st.columns(2)
    with col_m1:
        if st.button("📥 Загрузить текущий снепшот", key="btn_snapshot"):
            result = api_post("/api/collector/snapshot")
            if result:
                if result.get("status") == "busy":
                    st.warning(result.get("message"))
                else:
                    st.success(result.get("message", "Запущено в фоне"))

        if st.button("📊 Вычислить агрегаты", key="btn_compute_agg"):
            result = api_post("/api/collector/aggregates")
            if result:
                if result.get("status") == "busy":
                    st.warning(result.get("message"))
                else:
                    st.success(result.get("message", "Запущено в фоне"))

        if st.button("🔧 Обогатить описания (все)", key="btn_enrich_all"):
            result = api_post("/api/collector/enrich", params={"limit": 5000})
            if result:
                if result.get("status") == "busy":
                    st.warning(result.get("message"))
                else:
                    st.success(result.get("message", "Запущено в фоне"))

    with col_m2:
        st.markdown("**Загрузка исторических данных**")
        hist_board = st.selectbox("Борд", ["ALL", "TQOB", "TQCB", "TQRD", "TQOD"], key="hist_board_manage")
        hist_from_manage = st.text_input("С даты (YYYY-MM-DD)", value="2013-03-25", key="hist_from_manage")
        if st.button("📜 Загрузить историю", key="btn_load_hist"):
            params = {"from_date": hist_from_manage}
            if hist_board != "ALL":
                params["board"] = hist_board
            result = api_post("/api/collector/history", params=params)
            if result:
                if result.get("status") == "busy":
                    st.warning(result.get("message"))
                else:
                    st.success(result.get("message", "Запущено в фоне — проверяйте статус"))

    if st.button("🔄 Обновить статус"):
        st.rerun()

with tab_db:
    st.subheader("🗄️ Просмотр базы данных")
    cb_url = CLOUDBEAVER_URL

    if not cb_url:
        cb_url = st.text_input(
            "URL CloudBeaver",
            value="",
            key="cb_url_input",
        )

    st.markdown(
        "Веб-интерфейс базы данных (CloudBeaver). "
        "Логин: `admin`, пароль: `Admin123`. "
        "Подключение **MOEX Bonds DB** — без пароля."
    )

    if cb_url:
        st.markdown(
            f'[🔗 Открыть CloudBeaver в новом окне]({cb_url})',
            unsafe_allow_html=True,
        )
