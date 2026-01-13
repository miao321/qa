"""
股票推荐引擎
基于技术指标（MACD/KDJ/RSI）筛选买入/卖出信号
"""
import pandas as pd
import streamlit as st
from typing import List, Tuple
import re


# ==================== 股票池筛选 ====================
def is_tradable_stock(code: str, name: str) -> bool:
    """
    判断是否为普通账户可交易股票
    - 沪深主板：600xxx/000xxx/001xxx/002xxx
    - 排除：创业板(300xxx)、科创板(688xxx)、ST股票
    """
    # 检查代码格式
    if not re.match(r'^(600|000|001|002)\d{3}$', code):
        return False

    # 排除ST股票
    if 'ST' in name.upper() or '*' in name:
        return False

    return True


@st.cache_data(ttl=3600)  # 缓存1小时
def get_tradable_stock_list() -> pd.DataFrame:
    """
    获取可交易股票列表（沪深主板）
    """
    try:
        import akshare as ak

        # 使用东方财富实时行情（包含全市场）
        df_all = ak.stock_zh_a_spot_em()

        if df_all is None or df_all.empty:
            raise Exception("获取股票列表为空")

        # 筛选符合条件的股票
        all_stocks = []
        for _, row in df_all.iterrows():
            code = row.get('代码', '')
            name = row.get('名称', '')
            if is_tradable_stock(code, name):
                all_stocks.append({'code': code, 'name': name})

        # 去重并返回
        df_result = pd.DataFrame(all_stocks).drop_duplicates(subset=['code'])
        return df_result

    except Exception as e:
        st.error(f"获取股票列表失败: {e}")
        # 返回默认列表（沪深主板部分股票）
        return pd.DataFrame({
            'code': ['600519', '601318', '600036', '000001', '000002', '002594',
                     '000100', '600313'],
            'name': ['贵州茅台', '中国平安', '招商银行', '平安银行', '万科A', '比亚迪',
                     'TCL科技', '农发种业']
        })


# ==================== 技术指标计算 ====================
def calc_macd(df: pd.DataFrame) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """计算 MACD 指标"""
    ema_fast = df['Close'].ewm(span=12, adjust=False).mean()
    ema_slow = df['Close'].ewm(span=26, adjust=False).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=9, adjust=False).mean()
    macd = (dif - dea) * 2
    return dif, dea, macd


def calc_kdj(df: pd.DataFrame, n: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """计算 KDJ 指标"""
    low_n = df['Low'].rolling(window=n).min()
    high_n = df['High'].rolling(window=n).max()
    rsv = (df['Close'] - low_n) / (high_n - low_n) * 100
    rsv = rsv.fillna(50)
    k = rsv.ewm(alpha=1/3, adjust=False).mean()
    d = k.ewm(alpha=1/3, adjust=False).mean()
    j = 3 * k - 2 * d
    return k, d, j


def calc_rsi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """计算 RSI 指标"""
    delta = df['Close'].diff()
    gain = delta.where(delta > 0, 0)
    loss = (-delta).where(delta < 0, 0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


# ==================== 信号判断 ====================
def calc_signal_score(df: pd.DataFrame, signal_type: str) -> float:
    """
    计算信号强度评分（0-100）
    signal_type: 'buy' 或 'sell'
    """
    if df.empty or len(df) < 30:
        return 0

    try:
        # 计算指标
        dif, dea, macd = calc_macd(df)
        k, d, j = calc_kdj(df)
        rsi = calc_rsi(df)

        # 获取最新值和前一个值（用于判断交叉）
        dif_now, dif_prev = dif.iloc[-1], dif.iloc[-2]
        dea_now, dea_prev = dea.iloc[-1], dea.iloc[-2]
        j_now = j.iloc[-1]
        rsi_now = rsi.iloc[-1]

        score = 0

        if signal_type == 'buy':
            # 买入信号
            # 1. MACD金叉（DIF上穿DEA）：40分
            if dif_now > dea_now and dif_prev <= dea_prev:
                score += 40
            elif dif_now > dea_now:  # 已经金叉
                score += 20

            # 2. KDJ超卖（J<30）：30分
            if j_now < 30:
                score += 30 * (1 - j_now / 30)  # 越低分数越高

            # 3. RSI超卖（RSI<40）：30分
            if rsi_now < 40:
                score += 30 * (1 - rsi_now / 40)

        elif signal_type == 'sell':
            # 卖出信号
            # 1. MACD死叉（DIF下穿DEA）：40分
            if dif_now < dea_now and dif_prev >= dea_prev:
                score += 40
            elif dif_now < dea_now:  # 已经死叉
                score += 20

            # 2. KDJ超买（J>70）：30分
            if j_now > 70:
                score += 30 * ((j_now - 70) / 30)  # 越高分数越高

            # 3. RSI超买（RSI>60）：30分
            if rsi_now > 60:
                score += 30 * ((rsi_now - 60) / 40)

        return min(score, 100)  # 最高100分

    except Exception:
        return 0


# ==================== 推荐引擎 ====================
@st.cache_data(ttl=3600, show_spinner=False)
def get_stock_recommendations(top_n: int = 20, max_scan: int = 100) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    生成股票推荐列表
    top_n: 推荐数量
    max_scan: 最大扫描股票数（性能优化）
    返回：(买入推荐, 卖出推荐)
    """
    import akshare as ak

    # 获取股票列表
    stock_list = get_tradable_stock_list()

    if stock_list.empty:
        return pd.DataFrame(), pd.DataFrame()

    # 限制扫描数量（性能优化）
    stock_list = stock_list.head(max_scan)

    buy_signals = []
    sell_signals = []

    # 进度条
    progress_bar = st.progress(0)
    status_text = st.empty()

    total = len(stock_list)

    for idx, row in stock_list.iterrows():
        code = row['code']
        name = row['name']

        # 更新进度
        progress = (idx + 1) / total
        progress_bar.progress(progress)
        status_text.text(f"正在分析 {code} {name} ({idx + 1}/{total})")

        try:
            # 获取股票数据（60天）
            df = ak.stock_zh_a_hist(symbol=code, period="daily", adjust="qfq")
            if df.empty or len(df) < 30:
                continue

            # 数据预处理
            df['Date'] = pd.to_datetime(df['日期'])
            df = df.rename(columns={
                '开盘': 'Open',
                '收盘': 'Close',
                '最高': 'High',
                '最低': 'Low',
                '成交量': 'Volume'
            })
            df = df.set_index('Date')
            df = df[['Open', 'High', 'Low', 'Close', 'Volume']].tail(60)

            # 计算信号评分
            buy_score = calc_signal_score(df, 'buy')
            sell_score = calc_signal_score(df, 'sell')

            # 获取最新价格信息
            latest = df.iloc[-1]
            prev = df.iloc[-2] if len(df) > 1 else latest
            change = latest['Close'] - prev['Close']
            pct_change = (change / prev['Close']) * 100 if prev['Close'] != 0 else 0

            # 收集买入信号
            if buy_score > 30:  # 阈值：30分以上
                buy_signals.append({
                    'code': code,
                    'name': name,
                    'score': round(buy_score, 1),
                    'price': latest['Close'],
                    'change': change,
                    'pct_change': pct_change
                })

            # 收集卖出信号
            if sell_score > 30:
                sell_signals.append({
                    'code': code,
                    'name': name,
                    'score': round(sell_score, 1),
                    'price': latest['Close'],
                    'change': change,
                    'pct_change': pct_change
                })

        except Exception as e:
            # 跳过失败的股票
            continue

    # 清除进度显示
    progress_bar.empty()
    status_text.empty()

    # 转换为DataFrame并排序
    df_buy = pd.DataFrame(buy_signals).sort_values('score', ascending=False).head(top_n)
    df_sell = pd.DataFrame(sell_signals).sort_values('score', ascending=False).head(top_n)

    return df_buy, df_sell
