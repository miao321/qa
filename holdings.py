"""
持有股票管理模块
管理用户持仓，分析加仓机会
"""
import pandas as pd
import streamlit as st
from typing import Dict, List
import akshare as ak


# ==================== 持仓数据 ====================
# 用户持仓（可后续改为数据库或文件存储）
HOLDINGS = [
    {'code': '000100', 'name': 'TCL科技', 'cost': 10.425, 'shares': 0},  # 股数可后续添加
    {'code': '600313', 'name': '农发种业', 'cost': 9.703, 'shares': 0},
]


def get_holdings() -> pd.DataFrame:
    """获取持仓列表"""
    return pd.DataFrame(HOLDINGS)


# ==================== 持仓分析 ====================
def analyze_holding(code: str, cost: float) -> Dict:
    """
    分析单只持仓股票
    返回：当前价、盈亏、加仓建议等
    """
    try:
        # 获取实时行情
        df = ak.stock_zh_a_hist(symbol=code, period="daily", adjust="qfq")
        if df.empty or len(df) < 30:
            return {'error': '数据不足'}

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

        # 获取最新价格
        latest = df.iloc[-1]
        current_price = latest['Close']

        # 计算盈亏
        profit = current_price - cost
        profit_pct = (profit / cost) * 100

        # 计算技术指标
        from recommender import calc_macd, calc_kdj, calc_rsi, calc_signal_score

        dif, dea, macd = calc_macd(df)
        k, d, j = calc_kdj(df)
        rsi = calc_rsi(df)

        # 获取最新指标值
        latest_dif = dif.iloc[-1]
        latest_dea = dea.iloc[-1]
        latest_j = j.iloc[-1]
        latest_rsi = rsi.iloc[-1]

        # 计算买入信号评分
        buy_score = calc_signal_score(df, 'buy')

        # 判断加仓建议
        suggestion = ""
        if buy_score > 60:
            suggestion = "强烈建议加仓"
            reason = "多个技术指标显示超卖反弹机会"
        elif buy_score > 40:
            suggestion = "可考虑加仓"
            reason = "部分技术指标显示买入信号"
        elif profit_pct < -10 and latest_j < 30:
            suggestion = "摊薄成本机会"
            reason = f"已跌{abs(profit_pct):.1f}%且KDJ超卖"
        else:
            suggestion = "暂不建议加仓"
            reason = "技术指标偏中性或超买"

        # 返回分析结果
        return {
            'current_price': current_price,
            'cost': cost,
            'profit': profit,
            'profit_pct': profit_pct,
            'buy_score': buy_score,
            'suggestion': suggestion,
            'reason': reason,
            'indicators': {
                'MACD': f"DIF={latest_dif:.2f}, DEA={latest_dea:.2f}",
                'KDJ': f"J={latest_j:.1f}",
                'RSI': f"{latest_rsi:.1f}"
            }
        }

    except Exception as e:
        return {'error': str(e)}


def analyze_all_holdings() -> pd.DataFrame:
    """
    分析所有持仓股票
    返回：DataFrame包含分析结果
    """
    holdings = get_holdings()
    results = []

    for _, row in holdings.iterrows():
        code = row['code']
        name = row['name']
        cost = row['cost']

        analysis = analyze_holding(code, cost)

        if 'error' not in analysis:
            results.append({
                'code': code,
                'name': name,
                'cost': cost,
                'current_price': analysis['current_price'],
                'profit': analysis['profit'],
                'profit_pct': analysis['profit_pct'],
                'buy_score': analysis['buy_score'],
                'suggestion': analysis['suggestion'],
                'reason': analysis['reason'],
                'indicators': analysis['indicators']
            })
        else:
            results.append({
                'code': code,
                'name': name,
                'cost': cost,
                'current_price': 0,
                'profit': 0,
                'profit_pct': 0,
                'buy_score': 0,
                'suggestion': '数据错误',
                'reason': analysis['error'],
                'indicators': {}
            })

    return pd.DataFrame(results)
