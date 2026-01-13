"""
A股量化图表分析工具
包含: K线、均线、MACD、KDJ、RSI 指标

使用前安装依赖:
    pip install akshare mplfinance pandas

运行:
    python stock_chart.py
"""

import akshare as ak
import pandas as pd
import mplfinance as mpf
import matplotlib
matplotlib.use('Agg')  # 无GUI后端，保存为图片
import matplotlib.pyplot as plt

# 设置中文字体
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False


# ==================== 数据获取 ====================

def get_stock_data(code: str, days: int = 120) -> pd.DataFrame:
    """
    获取A股日K数据

    参数:
        code: 股票代码，如 "600519"
        days: 获取最近多少天的数据

    返回:
        DataFrame，包含 Open/High/Low/Close/Volume
    """
    df = ak.stock_zh_a_hist(symbol=code, period="daily", adjust="qfq")
    df.index = pd.to_datetime(df['日期'])
    df = df.rename(columns={
        '开盘': 'Open',
        '收盘': 'Close',
        '最高': 'High',
        '最低': 'Low',
        '成交量': 'Volume'
    })
    return df[['Open', 'High', 'Low', 'Close', 'Volume']].tail(days)


# ==================== 技术指标计算 ====================

def calc_macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9):
    """
    计算 MACD 指标

    MACD = 趋势跟踪指标
    - DIF: 快线（12日EMA - 26日EMA）
    - DEA: 慢线（DIF的9日EMA）
    - MACD柱: (DIF - DEA) * 2

    用法:
    - 金叉（DIF上穿DEA）→ 买入信号
    - 死叉（DIF下穿DEA）→ 卖出信号
    - 红柱变长 → 涨势加强
    - 绿柱变长 → 跌势加强
    """
    ema_fast = df['Close'].ewm(span=fast, adjust=False).mean()
    ema_slow = df['Close'].ewm(span=slow, adjust=False).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=signal, adjust=False).mean()
    macd = (dif - dea) * 2
    return dif, dea, macd


def calc_kdj(df: pd.DataFrame, n: int = 9, m1: int = 3, m2: int = 3):
    """
    计算 KDJ 指标（随机指标）

    用途: 判断超买超卖
    - K: 快速随机值
    - D: K的平均值
    - J: 3K - 2D（最敏感）

    用法:
    - J > 100 → 超买（可能回调）
    - J < 0   → 超卖（可能反弹）
    - K上穿D  → 金叉（买入）
    - K下穿D  → 死叉（卖出）
    """
    low_n = df['Low'].rolling(window=n).min()
    high_n = df['High'].rolling(window=n).max()

    # RSV = (收盘价 - N日最低) / (N日最高 - N日最低) * 100
    rsv = (df['Close'] - low_n) / (high_n - low_n) * 100
    rsv = rsv.fillna(50)  # 处理初始NaN

    # K = RSV的M1日移动平均
    k = rsv.ewm(alpha=1/m1, adjust=False).mean()
    # D = K的M2日移动平均
    d = k.ewm(alpha=1/m2, adjust=False).mean()
    # J = 3K - 2D
    j = 3 * k - 2 * d

    return k, d, j


def calc_rsi(df: pd.DataFrame, period: int = 14):
    """
    计算 RSI 指标（相对强弱指标）

    用途: 衡量涨跌力度
    - RSI = 平均涨幅 / (平均涨幅 + 平均跌幅) * 100

    用法:
    - RSI > 70 → 超买（多头力量衰竭）
    - RSI < 30 → 超卖（空头力量衰竭）
    - RSI = 50 → 多空平衡
    """
    delta = df['Close'].diff()

    gain = delta.where(delta > 0, 0)
    loss = (-delta).where(delta < 0, 0)

    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))

    return rsi


# ==================== 绑图函数 ====================

def plot_full_chart(code: str, name: str, days: int = 120):
    """
    绑制完整的技术分析图表

    包含:
    - K线 + 5/10/20日均线
    - 成交量
    - MACD
    - KDJ
    - RSI
    """
    # 获取数据
    df = get_stock_data(code, days)

    # 计算指标
    dif, dea, macd = calc_macd(df)
    k, d, j = calc_kdj(df)
    rsi = calc_rsi(df)

    # 准备附加图表
    apds = [
        # MACD (panel 2)
        mpf.make_addplot(dif, panel=2, color='blue', ylabel='MACD'),
        mpf.make_addplot(dea, panel=2, color='orange'),
        mpf.make_addplot(macd, panel=2, type='bar',
                         color=['green' if v < 0 else 'red' for v in macd]),

        # KDJ (panel 3)
        mpf.make_addplot(k, panel=3, color='blue', ylabel='KDJ'),
        mpf.make_addplot(d, panel=3, color='orange'),
        mpf.make_addplot(j, panel=3, color='purple'),

        # RSI (panel 4)
        mpf.make_addplot(rsi, panel=4, color='purple', ylabel='RSI'),
        # RSI 超买超卖线
        mpf.make_addplot([70] * len(df), panel=4, color='red', linestyle='--'),
        mpf.make_addplot([30] * len(df), panel=4, color='green', linestyle='--'),
    ]

    # 保存图片
    filename = f'{code}_{name}.png'
    mpf.plot(
        df,
        type='candle',
        mav=(5, 10, 20),
        volume=True,
        addplot=apds,
        title=f'\n{name} ({code}) 技术分析',
        style='charles',
        figsize=(14, 12),
        panel_ratios=(4, 1, 1.5, 1.5, 1),  # K线:成交量:MACD:KDJ:RSI
        datetime_format='%Y-%m-%d',
        savefig=filename,
    )
    print(f'图表已保存: {filename}')


def plot_simple_chart(code: str, name: str, days: int = 60):
    """
    绑制简单图表（只有K线 + MACD）
    适合快速查看
    """
    df = get_stock_data(code, days)
    dif, dea, macd = calc_macd(df)

    apds = [
        mpf.make_addplot(dif, panel=2, color='blue', ylabel='MACD'),
        mpf.make_addplot(dea, panel=2, color='orange'),
        mpf.make_addplot(macd, panel=2, type='bar',
                         color=['green' if v < 0 else 'red' for v in macd]),
    ]

    filename = f'{code}_{name}_simple.png'
    mpf.plot(
        df,
        type='candle',
        mav=(5, 10, 20),
        volume=True,
        addplot=apds,
        title=f'\n{name} ({code})',
        style='charles',
        figsize=(12, 8),
        panel_ratios=(3, 1, 1),
        savefig=filename,
    )
    print(f'图表已保存: {filename}')


# ==================== 主程序 ====================

if __name__ == '__main__':
    # 常用股票代码
    stocks = {
        '600519': '贵州茅台',
        '000001': '平安银行',
        '300750': '宁德时代',
        '000858': '五粮液',
        '601318': '中国平安',
    }

    # 默认显示贵州茅台的完整图表
    print("正在获取数据并绑制图表...")
    print("提示: 关闭图表窗口后程序结束")
    print("-" * 40)

    # 完整图表（包含所有指标）
    plot_full_chart('600519', '贵州茅台')

    # 如果想看简单图表，取消下面的注释:
    # plot_simple_chart('600519', '贵州茅台')

    # 如果想看其他股票，修改代码或取消下面的注释:
    # plot_full_chart('300750', '宁德时代')
