from datetime import date
from pathlib import Path

import pandas as pd
import requests
import urllib3


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
WATCHLIST_FILE = BASE_DIR / "watchlist.csv"
UNIVERSE_FILE = BASE_DIR / "universe.csv"
CHIP_FILE = BASE_DIR / "chip.csv"
CHIP_DAILY_FILE = OUTPUT_DIR / "chip_daily.csv"
RESULT_FILE = OUTPUT_DIR / "stock_analysis_result.xlsx"
UNIVERSE_RESULT_FILE = OUTPUT_DIR / "universe_analysis_result.xlsx"
HISTORY_FILE = OUTPUT_DIR / "stock_analysis_history.csv"
MIN_RESULT_SUCCESS_RATIO = 0.8
AUTO_ADD_MIN_DEEPTREND_SCORE = 60
AUTO_ADD_MIN_CANDIDATE_SCORE = 70
AUTO_ADD_CANDIDATE_LIMIT = 3

COL_STOCK_CODE = "\u80a1\u7968\u4ee3\u865f"
COL_STOCK_NAME = "\u80a1\u7968\u540d\u7a31"
COL_ASSET_TYPE = "\u8cc7\u7522\u985e\u578b"
COL_DEEPTREND_SCORE = "DeepTrend\u5206\u6578"
COL_SCORE_CHANGE = "\u5206\u6578\u8b8a\u5316"
COL_STATUS = "\u72c0\u614b"
COL_JUDGEMENT = "\u7d9c\u5408\u5224\u65b7"
COL_TECHNICAL = "\u6280\u8853\u9762"
COL_CHIP = "\u7c4c\u78bc\u9762"

OUTPUT_DIR.mkdir(exist_ok=True)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def stock_code_key(value):
    return str(value).strip().split(".")[0]


def text_contains_any(series, words):
    flags = pd.Series(False, index=series.index)
    for word in words:
        flags = flags | series.str.contains(word, regex=False, na=False)
    return flags


def build_candidate_scores(universe_df):
    candidate_df = universe_df.copy()

    for column in [COL_DEEPTREND_SCORE, COL_SCORE_CHANGE]:
        if column in candidate_df.columns:
            candidate_df[column] = pd.to_numeric(candidate_df[column], errors="coerce").fillna(0)
        else:
            candidate_df[column] = 0

    text_source = pd.Series("", index=candidate_df.index)
    for column in [COL_STATUS, COL_JUDGEMENT, COL_TECHNICAL, COL_CHIP]:
        if column in candidate_df.columns:
            text_source = text_source + candidate_df[column].fillna("").astype(str)

    deeptrend_score = candidate_df[COL_DEEPTREND_SCORE]
    score_change = candidate_df[COL_SCORE_CHANGE]

    candidate_df["candidate_score"] = (
        deeptrend_score.ge(40).astype(int) * 20
        + score_change.gt(0).astype(int) * 20
        + score_change.ge(10).astype(int) * 15
        + score_change.ge(20).astype(int) * 20
        + text_contains_any(text_source, ["\u63a5\u8fd120\u65e5\u9ad8"]).astype(int) * 10
        + text_contains_any(text_source, ["\u7a81\u783420\u65e5\u9ad8", "\u5e36\u91cf\u7a81\u783420\u65e5\u9ad8"]).astype(int) * 20
        + text_contains_any(text_source, ["\u7206\u91cf", "\u6210\u4ea4\u91cf\u653e\u5927", "\u91cf\u80fd\u6eab\u548c\u653e\u5927", "\u91cf\u80fd"]).astype(int) * 15
        + text_contains_any(text_source, ["\u591a\u982d\u6392\u5217"]).astype(int) * 10
        + text_contains_any(text_source, ["\u8f49\u5f37", "\u5f37\u52e2", "\u504f\u591a"]).astype(int) * 10
        - (deeptrend_score.ge(60) & score_change.le(2)).astype(int) * 15
    )

    return candidate_df


def auto_add_universe_candidates_to_watchlist():
    if not UNIVERSE_RESULT_FILE.exists() or not WATCHLIST_FILE.exists():
        return []

    try:
        universe_df = pd.read_excel(UNIVERSE_RESULT_FILE)
        watchlist_df = pd.read_csv(WATCHLIST_FILE)
    except Exception as exc:
        print(f"auto add candidates skipped: {exc}")
        return []

    required_columns = {COL_STOCK_CODE, COL_STOCK_NAME, COL_DEEPTREND_SCORE}
    if universe_df.empty or not required_columns.issubset(universe_df.columns):
        return []
    if "ticker" not in watchlist_df.columns or "name" not in watchlist_df.columns:
        return []

    candidate_df = build_candidate_scores(universe_df)
    if COL_ASSET_TYPE in candidate_df.columns:
        candidate_df = candidate_df[candidate_df[COL_ASSET_TYPE].astype(str).str.upper().ne("ETF")].copy()

    existing_codes = set(watchlist_df["ticker"].map(stock_code_key))
    candidate_df["code_key"] = candidate_df[COL_STOCK_CODE].map(stock_code_key)
    candidate_df = candidate_df[
        candidate_df[COL_DEEPTREND_SCORE].ge(AUTO_ADD_MIN_DEEPTREND_SCORE)
        & candidate_df["candidate_score"].ge(AUTO_ADD_MIN_CANDIDATE_SCORE)
        & ~candidate_df["code_key"].isin(existing_codes)
    ].copy()

    if candidate_df.empty:
        return []

    candidate_df = candidate_df.sort_values(
        ["candidate_score", COL_DEEPTREND_SCORE],
        ascending=[False, False],
    ).head(AUTO_ADD_CANDIDATE_LIMIT)

    additions = pd.DataFrame(
        {
            "ticker": candidate_df[COL_STOCK_CODE].astype(str),
            "name": candidate_df[COL_STOCK_NAME].astype(str),
            "asset_type": "stock",
        }
    )

    updated_df = pd.concat([watchlist_df, additions], ignore_index=True)
    updated_df = updated_df.drop_duplicates(subset=["ticker"], keep="first")
    updated_df.to_csv(WATCHLIST_FILE, index=False, encoding="utf-8-sig")

    added_names = additions.apply(lambda row: f"{row['ticker']} {row['name']}", axis=1).tolist()
    print(f"auto added candidates to watchlist: {', '.join(added_names)}")
    return added_names


def to_float(value):
    try:
        text = str(value).replace(",", "").replace("--", "").strip()
        if text in ["", "-", "nan", "None"]:
            return 0
        return float(text)
    except (TypeError, ValueError):
        return 0


def latest_chip_daily_date():
    if not CHIP_DAILY_FILE.exists():
        return ""
    try:
        chip_daily_df = pd.read_csv(CHIP_DAILY_FILE, usecols=["date"])
    except Exception:
        return ""
    dates = pd.to_datetime(chip_daily_df["date"], errors="coerce").dropna()
    if dates.empty:
        return ""
    return dates.max().date().isoformat()


def parse_roc_date(value):
    parts = str(value).split("/")
    if len(parts) != 3:
        return None

    try:
        return date(int(parts[0]) + 1911, int(parts[1]), int(parts[2]))
    except ValueError:
        return None


def recent_month_starts(month_count=4):
    today = date.today()
    year = today.year
    month = today.month
    starts = []

    for _ in range(month_count):
        starts.append(f"{year}{month:02d}01")
        month -= 1
        if month == 0:
            month = 12
            year -= 1

    return starts


def normalize_chip_ticker(ticker):
    code = str(ticker).strip().split(".")[0]
    return f"{code}.TW"


def fetch_twse_history(code, month_starts=None):
    rows = []
    headers = {"User-Agent": "Mozilla/5.0"}

    for month_start in (recent_month_starts() if month_starts is None else month_starts):
        try:
            response = requests.get(
                "https://www.twse.com.tw/exchangeReport/STOCK_DAY",
                params={"response": "json", "date": month_start, "stockNo": code},
                timeout=15,
                verify=False,
                headers=headers,
            )
            payload = response.json()
        except Exception:
            continue

        if payload.get("stat") != "OK":
            continue

        for row in payload.get("data", []):
            trade_date = parse_roc_date(row[0])
            if not trade_date:
                continue

            rows.append(
                {
                    "日期": trade_date,
                    "開盤價": to_float(row[3]),
                    "最高價": to_float(row[4]),
                    "最低價": to_float(row[5]),
                    "收盤價": to_float(row[6]),
                    "成交量": to_float(row[1]),
                }
            )

    return rows


def fetch_tpex_history(code, month_starts=None):
    rows = []
    headers = {"User-Agent": "Mozilla/5.0"}

    for month_start in (recent_month_starts() if month_starts is None else month_starts):
        try:
            response = requests.get(
                "https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock",
                params={"date": f"{month_start[:4]}/{month_start[4:6]}/01", "code": code, "response": "json"},
                timeout=15,
                verify=False,
                headers=headers,
            )
            tables = response.json().get("tables", [])
        except Exception:
            continue

        data_rows = tables[0].get("data", []) if tables else []

        for row in data_rows:
            trade_date = parse_roc_date(row[0])
            if not trade_date:
                continue

            rows.append(
                {
                    "日期": trade_date,
                    "開盤價": to_float(row[3]),
                    "最高價": to_float(row[4]),
                    "最低價": to_float(row[5]),
                    "收盤價": to_float(row[6]),
                    "成交量": to_float(row[1]) * 1000,
                }
            )

    return rows


def get_official_history(ticker):
    text = str(ticker).strip()
    code = text.split(".")[0]

    if text.endswith(".TWO"):
        candidates = [("TWO", fetch_tpex_history), ("TW", fetch_twse_history)]
    else:
        candidates = [("TW", fetch_twse_history), ("TWO", fetch_tpex_history)]

    for suffix, fetcher in candidates:
        rows = fetcher(code)
        if rows:
            history = pd.DataFrame(rows)
            history = history.dropna(subset=["日期"])
            history = history.sort_values("日期").drop_duplicates(subset=["日期"], keep="last")
            history = history.tail(80).reset_index(drop=True)
            return f"{code}.{suffix}", history

    return text, pd.DataFrame()


def generate_ai_comment(judgement, technical_reasons, chip_reasons, score):
    reasons = technical_reasons + chip_reasons
    reason_text = "、".join(reasons) if reasons else "目前訊號不明顯"

    if score >= 70:
        return f"強勢偏多：{reason_text}。可列入優先觀察，但仍需留意乖離與量能是否過熱。"
    if score >= 50:
        return f"偏多觀察：{reason_text}。條件不差，適合等待拉回或突破確認。"
    if score >= 20:
        return f"整理觀察：{reason_text}。多空訊號混合，建議降低追價衝動。"

    return f"風險偏高：{reason_text}。目前不適合積極追蹤，等待結構改善。"


def load_previous_score_history():
    if not HISTORY_FILE.exists():
        return pd.DataFrame()

    try:
        history_df = pd.read_csv(HISTORY_FILE)
    except Exception:
        return pd.DataFrame()

    required_columns = {"snapshot_date", "股票代號"}
    if history_df.empty or not required_columns.issubset(history_df.columns):
        return pd.DataFrame()

    score_column = "DeepTrend分數"
    if score_column not in history_df.columns:
        return pd.DataFrame()

    history_df["snapshot_date"] = pd.to_datetime(history_df["snapshot_date"], errors="coerce")
    if "資料日期" in history_df.columns:
        market_dates = pd.to_datetime(history_df["資料日期"], errors="coerce")
        history_df["effective_date"] = market_dates.fillna(history_df["snapshot_date"])
    else:
        history_df["effective_date"] = history_df["snapshot_date"]
    history_df[score_column] = pd.to_numeric(history_df[score_column], errors="coerce")
    history_df["股票代號_key"] = history_df["股票代號"].map(stock_code_key)
    return history_df.dropna(subset=["effective_date", score_column])


def find_previous_score(history_df, ticker, current_market_date):
    if history_df.empty or not current_market_date:
        return None, None

    market_date = pd.to_datetime(current_market_date, errors="coerce")
    if pd.isna(market_date):
        return None, None

    stock_history = history_df[
        history_df["股票代號_key"].eq(stock_code_key(ticker))
        & history_df["effective_date"].lt(market_date)
    ]
    if stock_history.empty:
        return None, None

    latest_date = stock_history["effective_date"].max()
    latest_rows = stock_history[stock_history["effective_date"].eq(latest_date)]
    return latest_rows["DeepTrend分數"].iloc[-1], latest_date.date().isoformat()


def load_previous_result_rows(output_file):
    if not output_file.exists():
        return {}
    try:
        previous_df = pd.read_excel(output_file)
    except Exception:
        return {}
    if previous_df.empty or "股票代號" not in previous_df.columns:
        return {}
    return {
        stock_code_key(row["股票代號"]): row
        for _, row in previous_df.iterrows()
    }


def find_previous_result_score(previous_rows, ticker, current_market_date):
    previous_row = previous_rows.get(stock_code_key(ticker))
    if previous_row is None:
        return None, None

    market_date = pd.to_datetime(current_market_date, errors="coerce")
    saved_market_date = pd.to_datetime(previous_row.get("資料日期"), errors="coerce")
    if pd.isna(market_date) or pd.isna(saved_market_date):
        return None, None

    if saved_market_date < market_date:
        return previous_row.get("DeepTrend分數"), saved_market_date.date().isoformat()
    if saved_market_date == market_date:
        return previous_row.get("前次分數"), previous_row.get("前次資料日期")
    return None, None


def calculate_score_change(current_score, previous_score):
    if previous_score is None or pd.isna(previous_score):
        return None, None

    change = current_score - previous_score
    if previous_score == 0:
        return round(change, 2), None

    change_rate = change / abs(previous_score) * 100
    return round(change, 2), round(change_rate, 2)


def score_chip(chip_1d, chip_3d, chip_5d, chip_10d, foreign_5d, investment_5d):
    score = 0
    reasons = []

    if chip_1d > 0 and chip_3d > 0 and chip_5d > 0:
        score += 30
        reasons.append("法人連續偏買")
    elif chip_1d < 0 and chip_3d < 0 and chip_5d < 0:
        score -= 25
        reasons.append("法人連續偏賣")

    if chip_10d > 0 and chip_5d < 0 and chip_3d < 0:
        score -= 25
        reasons.append("中期買超轉短線賣壓")
    elif chip_10d < 0 and chip_5d < 0 and chip_3d >= 0:
        score += 15
        reasons.append("短線籌碼止穩")

    if chip_5d > 500000:
        score += 30
        reasons.append("5日法人明顯買超")
    elif chip_5d > 100000:
        score += 20
        reasons.append("5日法人買超")
    elif chip_5d > 50000:
        score += 10
        reasons.append("5日法人小幅買超")

    if chip_5d < -500000:
        score -= 30
        reasons.append("5日法人明顯賣超")
    elif chip_5d < -100000:
        score -= 20
        reasons.append("5日法人賣超")
    elif chip_5d < -50000:
        score -= 10
        reasons.append("5日法人小幅賣超")

    if not reasons:
        reasons.append("籌碼中性")

    if foreign_5d > 0 and investment_5d > 0:
        score += 20
        reasons.append("外資投信同步買超")
    elif foreign_5d < 0 and investment_5d < 0:
        score -= 20
        reasons.append("外資投信同步賣超")
    elif foreign_5d > 0 and investment_5d < 0:
        reasons.append("外資買投信賣")
    elif foreign_5d < 0 and investment_5d > 0:
        reasons.append("投信買外資賣")

    return score, reasons


def detect_volume_price_signal(close, prev_close, volume, avg_volume_5, previous_20d_high):
    signals = []
    score = 0
    change_pct = ((close - prev_close) / prev_close * 100) if prev_close else 0
    volume_ratio = (volume / avg_volume_5) if avg_volume_5 else 0

    if volume_ratio >= 2 and change_pct <= 0.5:
        signals.append("爆量價未漲")
        score -= 20

    if volume_ratio >= 1.5 and close > previous_20d_high:
        signals.append("帶量突破20日高點")
        score += 25

    if not signals:
        signals.append("無明顯異常")

    return score, signals


def score_technical(close, ma5, ma10, ma20, prev_ma5, prev_ma20, volume, avg_volume_5, recent_high, recent_low):
    score = 0
    reasons = []

    if close > ma5:
        score += 20
        reasons.append("站上5日線")
    else:
        score -= 20
        reasons.append("跌破5日線")

    if ma5 > ma10 > ma20:
        score += 25
        reasons.append("多頭排列")
    elif ma5 < ma10 < ma20:
        score -= 25
        reasons.append("空頭排列")

    if prev_ma5 <= prev_ma20 and ma5 > ma20:
        score += 25
        reasons.append("黃金交叉")

    if prev_ma5 >= prev_ma20 and ma5 < ma20 * 0.995:
        score -= 25
        reasons.append("死亡交叉")

    if volume > avg_volume_5 * 2:
        score += 20
        reasons.append("爆量")
    elif volume > avg_volume_5 * 1.5:
        score += 15
        reasons.append("成交量放大")
    elif volume > avg_volume_5:
        score += 10
        reasons.append("量能溫和放大")
    else:
        reasons.append("量能未放大")

    if close >= recent_high:
        score += 25
        reasons.append("突破20日高點")
    elif close >= recent_high * 0.98:
        score += 15
        reasons.append("接近20日高點")

    if close < recent_low:
        score -= 25
        reasons.append("跌破20日低點")
    elif close <= recent_low * 1.05:
        score -= 10
        reasons.append("接近20日低點")

    return score, reasons


def classify_score(score):
    if score >= 70:
        return "🔥強勢", "強勢觀察"
    if score >= 50:
        return "👀觀察", "偏多觀察"
    if score >= 20:
        return "⚠️整理", "整理觀察"
    return "❌避開", "觀望"


def score_entry_position(close, ma5, ma10, ma20, volume, avg_volume_5, recent_high, recent_low, deeptrend_score, score_change):
    score = 0
    reasons = []

    if deeptrend_score >= 60:
        score += 20
        reasons.append("DT趨勢已轉強")
    elif deeptrend_score >= 40:
        score += 12
        reasons.append("DT進入觀察區")
    else:
        reasons.append("DT尚未轉強")

    if ma5 and close > ma5:
        ma5_bias = (close - ma5) / ma5 * 100
        if ma5_bias <= 3:
            score += 25
            reasons.append("貼近5MA")
        elif ma5_bias <= 7:
            score += 15
            reasons.append("5MA乖離尚可")
        elif ma5_bias <= 12:
            score += 5
            reasons.append("離5MA偏遠")
        else:
            score -= 20
            reasons.append("離5MA過遠")
    else:
        score -= 10
        reasons.append("尚未站上5MA")

    if ma5 and ma10 and ma20 and ma5 > ma10 > ma20:
        score += 15
        reasons.append("均線多頭排列")

    price_range = recent_high - recent_low
    if price_range > 0:
        position = (close - recent_low) / price_range
        if 0.45 <= position <= 0.85:
            score += 15
            reasons.append("位於20日區間中上緣")
        elif position > 0.95:
            score -= 8
            reasons.append("接近20日高位")
        elif position < 0.35:
            score += 5
            reasons.append("位置偏低但需等轉強")

    volume_ratio = volume / avg_volume_5 if avg_volume_5 else 0
    if 1.2 <= volume_ratio <= 1.8:
        score += 15
        reasons.append("量能溫和放大")
    elif 1.8 < volume_ratio <= 2.5:
        score += 8
        reasons.append("量能偏強")
    elif volume_ratio > 2.5:
        score -= 10
        reasons.append("爆量後不追價")

    if score_change is not None and not pd.isna(score_change):
        if 0 < score_change < 10:
            score += 8
            reasons.append("分數剛升溫")
        elif 10 <= score_change <= 25:
            score += 15
            reasons.append("分數明顯升溫")
        elif score_change > 25:
            score += 5
            reasons.append("分數升溫過快")
        elif score_change < 0:
            score -= 10
            reasons.append("分數轉弱")

    score = round(max(0, min(100, score)), 1)
    if score >= 75:
        judgement = "可優先研究"
    elif score >= 60:
        judgement = "進場位置尚可"
    elif score >= 45:
        judgement = "等待拉回確認"
    elif score >= 30:
        judgement = "偏高或條件不足"
    else:
        judgement = "暫不追價"

    return score, judgement, "、".join(reasons)


def infer_asset_type(row, ticker):
    value = str(row.get("asset_type", "")).strip().lower()
    if value in {"etf", "stock"}:
        return "ETF" if value == "etf" else "個股"

    group = str(row.get("group", "")).strip().lower()
    ticker_key = stock_code_key(ticker)
    if group == "etf" or ticker_key.startswith("00"):
        return "ETF"
    return "個股"


def load_previous_analysis_rows(output_file):
    fallback_frames = []

    if output_file.exists():
        try:
            previous_df = pd.read_excel(output_file)
            if not previous_df.empty:
                fallback_frames.append(previous_df)
        except Exception as exc:
            print(f"讀取上一份分析結果失敗，略過 fallback：{exc}")

    if HISTORY_FILE.exists():
        try:
            history_df = pd.read_csv(HISTORY_FILE)
            if not history_df.empty and "股票代號" in history_df.columns:
                history_df = history_df.copy()
                if "snapshot_date" in history_df.columns:
                    history_df["snapshot_date"] = pd.to_datetime(history_df["snapshot_date"], errors="coerce")
                    history_df = history_df.sort_values("snapshot_date")
                drop_cols = [col for col in ["snapshot_date", "snapshot_time", "source_file"] if col in history_df.columns]
                history_df = history_df.drop(columns=drop_cols)
                fallback_frames.append(history_df)
        except Exception as exc:
            print(f"讀取歷史快照失敗，略過 fallback：{exc}")

    if not fallback_frames:
        return pd.DataFrame()

    fallback_df = pd.concat(fallback_frames, ignore_index=True, sort=False)
    if fallback_df.empty or "股票代號" not in fallback_df.columns:
        return pd.DataFrame()

    fallback_df["股票代號_key"] = fallback_df["股票代號"].map(stock_code_key)
    fallback_df = fallback_df.dropna(subset=["股票代號_key"])
    return fallback_df.drop_duplicates(subset=["股票代號_key"], keep="last")


def fill_missing_analysis_rows(result_df, stock_list, output_file, label):
    if result_df.empty or "股票代號" not in result_df.columns or "ticker" not in stock_list.columns:
        return result_df

    expected_codes = stock_list["ticker"].astype(str).map(stock_code_key)
    result_codes = set(result_df["股票代號"].map(stock_code_key))
    missing_codes = [code for code in expected_codes if code not in result_codes]
    if not missing_codes:
        return result_df

    fallback_df = load_previous_analysis_rows(output_file)
    if fallback_df.empty:
        print(f"{label} 有 {len(missing_codes)} 檔本次抓取失敗，且找不到可補上的舊資料。")
        return result_df

    fallback_rows = fallback_df[fallback_df["股票代號_key"].isin(missing_codes)].copy()
    fallback_rows = fallback_rows.drop(columns=["股票代號_key"], errors="ignore")
    if fallback_rows.empty:
        print(f"{label} 有 {len(missing_codes)} 檔本次抓取失敗，歷史資料也沒有可補上的記錄。")
        return result_df

    for column in result_df.columns:
        if column not in fallback_rows.columns:
            fallback_rows[column] = pd.NA
    fallback_rows = fallback_rows[result_df.columns]
    restored_codes = fallback_rows["股票代號"].astype(str).map(stock_code_key).tolist()
    still_missing = sorted(set(missing_codes) - set(restored_codes))
    print(f"{label} 使用歷史資料補回 {len(restored_codes)} 檔：{', '.join(restored_codes[:20])}")
    if still_missing:
        print(f"{label} 仍有 {len(still_missing)} 檔沒有任何可補資料：{', '.join(still_missing[:20])}")

    return pd.concat([result_df, fallback_rows], ignore_index=True, sort=False)


def analyze_stock_list(input_file, output_file, label, use_previous_scores=True):
    stock_list = pd.read_csv(input_file)
    chip_data = pd.read_csv(CHIP_FILE)
    today_text = date.today().isoformat()
    chip_latest_date = latest_chip_daily_date()
    if chip_latest_date != today_text:
        print(
            f"chip_daily.csv latest date is {chip_latest_date or 'missing'}, not {today_text}. "
            "Using the latest available trading day."
        )

    previous_score_history = load_previous_score_history() if use_previous_scores else pd.DataFrame()
    previous_result_rows = load_previous_result_rows(output_file) if not use_previous_scores else {}
    results = []

    for _, row in stock_list.iterrows():
        original_ticker = str(row["ticker"]).strip()
        stock_name = row["name"]
        ticker, history = get_official_history(original_ticker)
        asset_type = infer_asset_type(row, ticker)

        print(f"正在分析 {stock_name} ({ticker})...")

        if history.empty or len(history) < 20:
            print(f"{stock_name} 官方日K資料不足，跳過")
            continue

        close_series = pd.to_numeric(history["收盤價"], errors="coerce").dropna()
        high_series = pd.to_numeric(history["最高價"], errors="coerce").dropna()
        low_series = pd.to_numeric(history["最低價"], errors="coerce").dropna()
        volume_series = pd.to_numeric(history["成交量"], errors="coerce").dropna()

        if len(close_series) < 20:
            print(f"{stock_name} 收盤價資料不足，跳過")
            continue

        close = float(close_series.iloc[-1])
        market_data_date = pd.to_datetime(history["日期"].iloc[-1], errors="coerce")
        market_data_date = "" if pd.isna(market_data_date) else market_data_date.date().isoformat()
        prev_close = float(close_series.iloc[-2])
        ma5_series = close_series.rolling(5).mean()
        ma10_series = close_series.rolling(10).mean()
        ma20_series = close_series.rolling(20).mean()

        ma5 = float(ma5_series.iloc[-1])
        ma10 = float(ma10_series.iloc[-1])
        ma20 = float(ma20_series.iloc[-1])
        prev_ma5 = float(ma5_series.iloc[-2])
        prev_ma20 = float(ma20_series.iloc[-2])

        volume = int(volume_series.iloc[-1])
        avg_volume_5 = float(volume_series.rolling(5).mean().iloc[-1])
        recent_high = float(high_series.tail(20).max())
        recent_low = float(low_series.tail(20).min())
        previous_20d_high = float(high_series.iloc[:-1].tail(20).max())

        chip_ticker = normalize_chip_ticker(ticker)
        chip_rows = chip_data[chip_data["ticker"].astype(str) == chip_ticker]

        chip_1d = chip_3d = chip_5d = chip_10d = 0
        foreign_1d = foreign_3d = foreign_5d = foreign_10d = 0
        investment_1d = investment_3d = investment_5d = investment_10d = 0
        dealer_1d = dealer_3d = dealer_5d = dealer_10d = 0
        if not chip_rows.empty:
            chip_1d = int(chip_rows["buy_sell_1d"].sum())
            chip_3d = int(chip_rows["buy_sell_3d"].sum())
            chip_5d = int(chip_rows["buy_sell_5d"].sum())
            chip_10d = int(chip_rows["buy_sell_10d"].sum())
            foreign_1d = int(chip_rows["foreign_1d"].sum()) if "foreign_1d" in chip_rows else 0
            foreign_3d = int(chip_rows["foreign_3d"].sum()) if "foreign_3d" in chip_rows else 0
            foreign_5d = int(chip_rows["foreign_5d"].sum()) if "foreign_5d" in chip_rows else 0
            foreign_10d = int(chip_rows["foreign_10d"].sum()) if "foreign_10d" in chip_rows else 0
            investment_1d = int(chip_rows["investment_1d"].sum()) if "investment_1d" in chip_rows else 0
            investment_3d = int(chip_rows["investment_3d"].sum()) if "investment_3d" in chip_rows else 0
            investment_5d = int(chip_rows["investment_5d"].sum()) if "investment_5d" in chip_rows else 0
            investment_10d = int(chip_rows["investment_10d"].sum()) if "investment_10d" in chip_rows else 0
            dealer_1d = int(chip_rows["dealer_1d"].sum()) if "dealer_1d" in chip_rows else 0
            dealer_3d = int(chip_rows["dealer_3d"].sum()) if "dealer_3d" in chip_rows else 0
            dealer_5d = int(chip_rows["dealer_5d"].sum()) if "dealer_5d" in chip_rows else 0
            dealer_10d = int(chip_rows["dealer_10d"].sum()) if "dealer_10d" in chip_rows else 0

        technical_score, technical_reasons = score_technical(
            close,
            ma5,
            ma10,
            ma20,
            prev_ma5,
            prev_ma20,
            volume,
            avg_volume_5,
            recent_high,
            recent_low,
        )
        chip_score, chip_reasons = score_chip(
            chip_1d,
            chip_3d,
            chip_5d,
            chip_10d,
            foreign_5d,
            investment_5d,
        )
        volume_price_score, volume_price_signals = detect_volume_price_signal(
            close,
            prev_close,
            volume,
            avg_volume_5,
            previous_20d_high,
        )
        score = technical_score * 0.4 + chip_score * 0.4 + volume_price_score * 0.2
        score = round(score, 2)
        if use_previous_scores:
            previous_score, previous_score_date = find_previous_score(
                previous_score_history,
                ticker,
                market_data_date,
            )
        else:
            previous_score, previous_score_date = find_previous_result_score(
                previous_result_rows,
                ticker,
                market_data_date,
            )
        score_change, score_change_rate = calculate_score_change(score, previous_score)
        entry_score, entry_judgement, entry_reasons = score_entry_position(
            close,
            ma5,
            ma10,
            ma20,
            volume,
            avg_volume_5,
            recent_high,
            recent_low,
            score,
            score_change,
        )
        technical_reasons = technical_reasons + [
            signal for signal in volume_price_signals if signal != "無明顯異常"
        ]
        status, judgement = classify_score(score)

        results.append(
            {
                "股票代號": ticker,
                "股票名稱": stock_name,
                "資產類型": asset_type,
                "資料日期": market_data_date,
                "籌碼資料日期": chip_latest_date or "",
                "收盤價": round(close, 2),
                "5日線": round(ma5, 2),
                "10日線": round(ma10, 2),
                "20日線": round(ma20, 2),
                "成交量": volume,
                "5日均量": round(avg_volume_5, 0),
                "20日高點": round(recent_high, 2),
                "20日低點": round(recent_low, 2),
                "量價異常": "、".join(volume_price_signals),
                "籌碼1日": chip_1d,
                "籌碼3日": chip_3d,
                "籌碼5日": chip_5d,
                "籌碼10日": chip_10d,
                "外資1日": foreign_1d,
                "外資3日": foreign_3d,
                "外資5日": foreign_5d,
                "外資10日": foreign_10d,
                "投信1日": investment_1d,
                "投信3日": investment_3d,
                "投信5日": investment_5d,
                "投信10日": investment_10d,
                "自營商1日": dealer_1d,
                "自營商3日": dealer_3d,
                "自營商5日": dealer_5d,
                "自營商10日": dealer_10d,
                "技術分數": score,
                "DeepTrend分數": score,
                "技術面分數": technical_score,
                "籌碼分數": chip_score,
                "量價分數": volume_price_score,
                "前次分數": previous_score,
                "前次資料日期": previous_score_date or "",
                "分數變化": score_change,
                "分數變化率": score_change_rate,
                "Entry Score": entry_score,
                "進場觀察分數": entry_score,
                "進場判讀": entry_judgement,
                "進場理由": entry_reasons,
                "狀態": status,
                "綜合判斷": judgement,
                "技術面": "、".join(technical_reasons),
                "籌碼面": "、".join(chip_reasons),
                "AI評語": generate_ai_comment(judgement, technical_reasons, chip_reasons, score),
            }
        )

    result_df = pd.DataFrame(results)

    if result_df.empty:
        raise RuntimeError(f"沒有產生任何 {label} 分析結果，請檢查官方資料來源或 {input_file.name}。")

    result_df = fill_missing_analysis_rows(result_df, stock_list, output_file, label)

    min_required_rows = int(len(stock_list) * MIN_RESULT_SUCCESS_RATIO)
    if len(result_df) < min_required_rows:
        raise RuntimeError(
            f"{label} analysis result is incomplete: {len(result_df)}/{len(stock_list)} rows. "
            f"Need at least {min_required_rows}. Existing result file was not overwritten."
        )

    result_df = result_df.sort_values(by="技術分數", ascending=False)
    result_df.to_excel(output_file, index=False)
    print(f"完成 {label}，已輸出 {output_file}")


def main():
    if UNIVERSE_FILE.exists():
        try:
            analyze_stock_list(UNIVERSE_FILE, UNIVERSE_RESULT_FILE, "universe", use_previous_scores=False)
        except Exception as exc:
            print(f"universe 分析失敗，保留上一份市場池結果：{exc}")

    auto_add_universe_candidates_to_watchlist()
    analyze_stock_list(WATCHLIST_FILE, RESULT_FILE, "watchlist", use_previous_scores=True)


if __name__ == "__main__":
    main()
