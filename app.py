"""
A股量化图表 Web 应用
交互式 K 线图 + MACD/KDJ/RSI 指标
支持双数据源：AkShare (日线) / PyTDX (实时)

运行方式:
    streamlit run app.py
"""

import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from datetime import datetime

# ==================== 页面配置 ====================
st.set_page_config(
    page_title="A股量化分析",
    page_icon="📈",
    layout="wide",
)

# 自定义样式
st.markdown("""
    <style>
    .block-container {
        padding-top: 1rem;
        padding-bottom: 1rem;
    }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    </style>
""", unsafe_allow_html=True)


# ==================== 数据源检测 ====================
@st.cache_resource
def check_pytdx_available():
    """检查 PyTDX 是否可用"""
    try:
        from pytdx.hq import TdxHq_API
        return True
    except ImportError:
        return False


PYTDX_AVAILABLE = check_pytdx_available()

# 通达信服务器列表（按地区分组）
TDX_SERVERS = {
    "深圳电信1": ("119.147.212.81", 7709),
    "深圳电信2": ("112.95.140.74", 7709),
    "上海电信": ("101.227.73.20", 7709),
    "北京联通": ("114.80.63.12", 7709),
    "广州电信": ("113.105.142.162", 7709),
}


# ==================== AkShare 数据获取 ====================
@st.cache_data(ttl=3600)  # 缓存1小时
def get_stock_data_akshare(code: str, days: int = 120) -> pd.DataFrame:
    """通过 AkShare 获取日K数据（延迟15-30分钟）"""
    try:
        import akshare as ak
        df = ak.stock_zh_a_hist(symbol=code, period="daily", adjust="qfq")
        df['Date'] = pd.to_datetime(df['日期'])
        df = df.rename(columns={
            '开盘': 'Open',
            '收盘': 'Close',
            '最高': 'High',
            '最低': 'Low',
            '成交量': 'Volume'
        })
        df = df.set_index('Date')
        return df[['Open', 'High', 'Low', 'Close', 'Volume']].tail(days)
    except Exception as e:
        st.error(f"AkShare 获取数据失败: {e}")
        return pd.DataFrame()


# ==================== PyTDX 数据获取 ====================
def get_market_code(stock_code: str) -> int:
    """根据股票代码判断市场（0=深圳，1=上海）"""
    if stock_code.startswith(('6', '7', '9')):
        return 1  # 上海
    else:
        return 0  # 深圳


@st.cache_data(ttl=60)  # 缓存1分钟（实时数据）
def get_stock_data_pytdx(code: str, days: int = 120, server_name: str = "深圳电信1") -> pd.DataFrame:
    """通过 PyTDX 获取实时数据"""
    try:
        from pytdx.hq import TdxHq_API

        api = TdxHq_API()
        server = TDX_SERVERS.get(server_name, TDX_SERVERS["深圳电信1"])

        with api.connect(server[0], server[1]):
            market = get_market_code(code)
            # 获取日K线数据
            data = api.get_security_bars(9, market, code, 0, days)  # 9=日线

            if not data:
                st.warning("PyTDX 未返回数据，请检查股票代码")
                return pd.DataFrame()

            df = api.to_df(data)
            df['Date'] = pd.to_datetime(df['datetime'])
            df = df.rename(columns={
                'open': 'Open',
                'close': 'Close',
                'high': 'High',
                'low': 'Low',
                'vol': 'Volume'
            })
            df = df.set_index('Date')
            return df[['Open', 'High', 'Low', 'Close', 'Volume']].sort_index()

    except Exception as e:
        st.error(f"PyTDX 获取数据失败: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=5)  # 缓存5秒（分时数据）
def get_realtime_quote_pytdx(code: str, server_name: str = "深圳电信1") -> dict:
    """获取实时行情报价"""
    try:
        from pytdx.hq import TdxHq_API

        api = TdxHq_API()
        server = TDX_SERVERS.get(server_name, TDX_SERVERS["深圳电信1"])

        with api.connect(server[0], server[1]):
            market = get_market_code(code)
            data = api.get_security_quotes([(market, code)])

            if data:
                q = data[0]
                return {
                    'price': q['price'],
                    'open': q['open'],
                    'high': q['high'],
                    'low': q['low'],
                    'last_close': q['last_close'],
                    'volume': q['vol'],
                    'amount': q['amount'],
                    'bid1': q['bid1'],
                    'ask1': q['ask1'],
                    'bid_vol1': q['bid_vol1'],
                    'ask_vol1': q['ask_vol1'],
                }
    except Exception as e:
        st.error(f"获取实时报价失败: {e}")
    return None


# ==================== 技术指标计算 ====================
def calc_macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9):
    """计算 MACD 指标"""
    ema_fast = df['Close'].ewm(span=fast, adjust=False).mean()
    ema_slow = df['Close'].ewm(span=slow, adjust=False).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=signal, adjust=False).mean()
    macd = (dif - dea) * 2
    return dif, dea, macd


def calc_kdj(df: pd.DataFrame, n: int = 9):
    """计算 KDJ 指标"""
    low_n = df['Low'].rolling(window=n).min()
    high_n = df['High'].rolling(window=n).max()
    rsv = (df['Close'] - low_n) / (high_n - low_n) * 100
    rsv = rsv.fillna(50)
    k = rsv.ewm(alpha=1/3, adjust=False).mean()
    d = k.ewm(alpha=1/3, adjust=False).mean()
    j = 3 * k - 2 * d
    return k, d, j


def calc_rsi(df: pd.DataFrame, period: int = 14):
    """计算 RSI 指标"""
    delta = df['Close'].diff()
    gain = delta.where(delta > 0, 0)
    loss = (-delta).where(delta < 0, 0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


# ==================== 绑图函数 ====================
def create_chart(df: pd.DataFrame, code: str, name: str,
                 show_macd: bool, show_kdj: bool, show_rsi: bool):
    """创建交互式图表"""

    # 计算需要的行数
    indicator_count = sum([show_macd, show_kdj, show_rsi])
    total_rows = 2 + indicator_count  # K线 + 成交量 + 指标

    # 设置行高比例
    if indicator_count == 0:
        row_heights = [0.7, 0.3]
    else:
        indicator_height = 0.4 / indicator_count
        row_heights = [0.45, 0.15] + [indicator_height] * indicator_count

    # 创建子图
    fig = make_subplots(
        rows=total_rows,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.02,
        row_heights=row_heights,
    )

    # -------- K线图 --------
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df['Open'],
            high=df['High'],
            low=df['Low'],
            close=df['Close'],
            name='K线',
            increasing_line_color='#ef5350',  # 红涨
            increasing_fillcolor='#ef5350',
            decreasing_line_color='#26a69a',  # 绿跌
            decreasing_fillcolor='#26a69a',
        ),
        row=1, col=1
    )

    # 均线
    for period, color in [(5, '#ff9800'), (10, '#2196f3'), (20, '#9c27b0')]:
        ma = df['Close'].rolling(window=period).mean()
        fig.add_trace(
            go.Scatter(x=df.index, y=ma, name=f'MA{period}',
                       line=dict(color=color, width=1)),
            row=1, col=1
        )

    # -------- 成交量 --------
    colors = ['#ef5350' if row['Close'] >= row['Open'] else '#26a69a'
              for _, row in df.iterrows()]
    fig.add_trace(
        go.Bar(x=df.index, y=df['Volume'], name='成交量',
               marker_color=colors, opacity=0.7),
        row=2, col=1
    )

    # -------- 指标图 --------
    current_row = 3

    if show_macd:
        dif, dea, macd = calc_macd(df)
        macd_colors = ['#ef5350' if v >= 0 else '#26a69a' for v in macd]
        fig.add_trace(go.Bar(x=df.index, y=macd, name='MACD', marker_color=macd_colors), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=df.index, y=dif, name='DIF', line=dict(color='#2196f3', width=1)), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=df.index, y=dea, name='DEA', line=dict(color='#ff9800', width=1)), row=current_row, col=1)
        fig.update_yaxes(title_text="MACD", row=current_row, col=1)
        current_row += 1

    if show_kdj:
        k, d, j = calc_kdj(df)
        fig.add_trace(go.Scatter(x=df.index, y=k, name='K', line=dict(color='#2196f3', width=1)), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=df.index, y=d, name='D', line=dict(color='#ff9800', width=1)), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=df.index, y=j, name='J', line=dict(color='#9c27b0', width=1)), row=current_row, col=1)
        fig.update_yaxes(title_text="KDJ", row=current_row, col=1)
        current_row += 1

    if show_rsi:
        rsi = calc_rsi(df)
        fig.add_trace(go.Scatter(x=df.index, y=rsi, name='RSI', line=dict(color='#9c27b0', width=1.5)), row=current_row, col=1)
        # 超买超卖区域
        fig.add_hrect(y0=70, y1=100, row=current_row, col=1, fillcolor="red", opacity=0.1, line_width=0)
        fig.add_hrect(y0=0, y1=30, row=current_row, col=1, fillcolor="green", opacity=0.1, line_width=0)
        fig.add_hline(y=70, row=current_row, col=1, line_dash="dash", line_color="red", line_width=1)
        fig.add_hline(y=30, row=current_row, col=1, line_dash="dash", line_color="green", line_width=1)
        fig.update_yaxes(title_text="RSI", row=current_row, col=1)

    # -------- 布局设置 --------
    fig.update_layout(
        title=dict(text=f"{name} ({code}) 技术分析", font=dict(size=20)),
        template='plotly_dark',
        height=600 + indicator_count * 150,
        hovermode='x unified',
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=50, r=50, t=80, b=50),
        xaxis_rangeslider_visible=False,
    )

    return fig


# ==================== 推荐页面 ====================
def show_recommendation_page():
    """显示股票推荐页面"""
    from recommender import get_stock_recommendations

    st.title("🎯 智能推荐")
    st.caption("基于 MACD/KDJ/RSI 技术指标的买卖信号")

    # 参数设置
    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        top_n = st.slider("推荐数量", min_value=5, max_value=50, value=20, step=5)
    with col2:
        max_scan = st.slider("扫描范围", min_value=50, max_value=500, value=100, step=50,
                             help="扫描的股票数量，越多越慢但结果越全面")
    with col3:
        if st.button("🔄 刷新", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    st.markdown("---")

    # 获取推荐
    with st.spinner("正在分析股票，请稍候..."):
        df_buy, df_sell = get_stock_recommendations(top_n, max_scan)

    # 显示结果
    col_buy, col_sell = st.columns(2)

    with col_buy:
        st.subheader("💚 买入推荐")
        if not df_buy.empty:
            # 格式化数据
            df_buy_display = df_buy.copy()
            df_buy_display['涨跌幅'] = df_buy_display['pct_change'].apply(lambda x: f"{x:+.2f}%")
            df_buy_display['当前价'] = df_buy_display['price'].apply(lambda x: f"¥{x:.2f}")
            df_buy_display['信号强度'] = df_buy_display['score'].apply(lambda x: f"{x:.0f}分")

            # 显示表格
            display_cols = ['code', 'name', '信号强度', '当前价', '涨跌幅']
            st.dataframe(
                df_buy_display[display_cols].rename(columns={
                    'code': '代码',
                    'name': '名称'
                }),
                use_container_width=True,
                hide_index=True
            )

            # 详细信息
            with st.expander("📊 查看详细信号"):
                for _, row in df_buy.iterrows():
                    st.markdown(f"""
                    **{row['name']} ({row['code']})**
                    - 信号强度：{row['score']:.0f}分
                    - 当前价：¥{row['price']:.2f} ({row['pct_change']:+.2f}%)
                    - 买入理由：技术指标显示超卖反弹机会
                    """)
        else:
            st.info("暂无符合条件的买入推荐")

    with col_sell:
        st.subheader("❤️ 卖出推荐")
        if not df_sell.empty:
            # 格式化数据
            df_sell_display = df_sell.copy()
            df_sell_display['涨跌幅'] = df_sell_display['pct_change'].apply(lambda x: f"{x:+.2f}%")
            df_sell_display['当前价'] = df_sell_display['price'].apply(lambda x: f"¥{x:.2f}")
            df_sell_display['信号强度'] = df_sell_display['score'].apply(lambda x: f"{x:.0f}分")

            # 显示表格
            display_cols = ['code', 'name', '信号强度', '当前价', '涨跌幅']
            st.dataframe(
                df_sell_display[display_cols].rename(columns={
                    'code': '代码',
                    'name': '名称'
                }),
                use_container_width=True,
                hide_index=True
            )

            # 详细信息
            with st.expander("📊 查看详细信号"):
                for _, row in df_sell.iterrows():
                    st.markdown(f"""
                    **{row['name']} ({row['code']})**
                    - 信号强度：{row['score']:.0f}分
                    - 当前价：¥{row['price']:.2f} ({row['pct_change']:+.2f}%)
                    - 卖出理由：技术指标显示超买回调风险
                    """)
        else:
            st.info("暂无符合条件的卖出推荐")

    # 说明
    st.markdown("---")
    with st.expander("ℹ️ 推荐逻辑说明"):
        st.markdown("""
        ### 买入信号评分规则（满分100）
        1. **MACD金叉**（40分）：DIF上穿DEA，趋势转强
        2. **KDJ超卖**（30分）：J值<30，短期超卖
        3. **RSI超卖**（30分）：RSI<40，相对弱势

        ### 卖出信号评分规则（满分100）
        1. **MACD死叉**（40分）：DIF下穿DEA，趋势转弱
        2. **KDJ超买**（30分）：J值>70，短期超买
        3. **RSI超买**（30分）：RSI>60，相对强势

        ### 股票筛选范围
        - 仅包含沪深主板（600/000/001/002开头）
        - 排除创业板（300xxx）、科创板（688xxx）
        - 排除ST股票

        **⚠️ 风险提示**：本推荐仅供参考，不构成投资建议，股市有风险，投资需谨慎。
        """)


# ==================== 持仓分析页面 ====================
def show_holdings_page():
    """显示持仓分析页面"""
    from holdings import analyze_all_holdings, get_holdings

    st.title("💼 我的持仓")
    st.caption("实时分析持仓股票，智能提示加仓机会")

    # 刷新按钮
    col1, col2, col3 = st.columns([3, 1, 1])
    with col3:
        if st.button("🔄 刷新", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    st.markdown("---")

    # 获取持仓列表
    holdings = get_holdings()

    if holdings.empty:
        st.info("暂无持仓股票")
        return

    # 分析持仓
    with st.spinner("正在分析持仓股票..."):
        results = analyze_all_holdings()

    if results.empty:
        st.error("分析失败，请稍后重试")
        return

    # 显示持仓概况
    st.subheader("📊 持仓概况")

    cols = st.columns(len(results))
    for idx, (_, row) in enumerate(results.iterrows()):
        with cols[idx]:
            profit_color = "normal" if row['profit_pct'] >= 0 else "inverse"
            st.metric(
                label=row['name'],
                value=f"¥{row['current_price']:.3f}",
                delta=f"{row['profit_pct']:+.2f}%",
                delta_color=profit_color
            )

    st.markdown("---")

    # 详细分析
    st.subheader("🎯 加仓建议")

    for _, row in results.iterrows():
        # 根据建议类型设置颜色
        if "强烈建议" in row['suggestion']:
            suggestion_color = "🟢"
        elif "可考虑" in row['suggestion'] or "摊薄成本" in row['suggestion']:
            suggestion_color = "🟡"
        else:
            suggestion_color = "🔴"

        # 显示卡片
        with st.expander(f"{suggestion_color} {row['name']} ({row['code']}) - {row['suggestion']}", expanded=True):
            col1, col2 = st.columns(2)

            with col1:
                st.markdown("### 基本信息")
                st.markdown(f"""
                - **成本价**：¥{row['cost']:.3f}
                - **当前价**：¥{row['current_price']:.3f}
                - **盈亏**：¥{row['profit']:+.3f} ({row['profit_pct']:+.2f}%)
                """)

            with col2:
                st.markdown("### 技术指标")
                for key, value in row['indicators'].items():
                    st.markdown(f"- **{key}**：{value}")

            # 建议详情
            st.markdown("### 💡 分析建议")
            st.markdown(f"""
            **信号强度**：{row['buy_score']:.0f}分

            **建议**：{row['suggestion']}

            **理由**：{row['reason']}
            """)

            # 操作建议
            if row['buy_score'] > 40:
                st.success(f"✅ 当前具备加仓条件，信号强度 {row['buy_score']:.0f}/100")
            elif row['profit_pct'] < -10:
                st.warning(f"⚠️ 已亏损 {abs(row['profit_pct']):.1f}%，可考虑摊薄成本")
            else:
                st.info("ℹ️ 暂无明显买入信号，建议观望")

    # 说明
    st.markdown("---")
    with st.expander("ℹ️ 加仓建议说明"):
        st.markdown("""
        ### 加仓判断逻辑

        1. **强烈建议加仓**（信号强度>60分）
           - MACD金叉 + KDJ超卖 + RSI超卖
           - 多个技术指标显示超卖反弹机会

        2. **可考虑加仓**（信号强度40-60分）
           - 部分技术指标显示买入信号
           - 可分批小仓位试探

        3. **摊薄成本机会**（亏损>10% + KDJ<30）
           - 股价大幅下跌且技术超卖
           - 适合长期持有者补仓降低成本

        4. **暂不建议加仓**
           - 技术指标偏中性或超买
           - 建议等待更好的买入时机

        **⚠️ 风险提示**：
        - 加仓前请评估自身风险承受能力
        - 建议分批加仓，控制仓位
        - 设置止损线，严格执行
        - 本分析仅供参考，不构成投资建议
        """)


# ==================== 个股分析页面 ====================
def show_stock_analysis_page():
    """显示个股分析页面（原main函数内容）"""
    st.title("📈 个股分析")

    # 侧边栏
    with st.sidebar:
        st.header("⚙️ 设置")

        # 数据源选择
        st.subheader("📡 数据源")
        if PYTDX_AVAILABLE:
            data_source = st.radio(
                "选择数据源",
                ["AkShare (日线，延迟15分钟)", "PyTDX (实时)"],
                help="AkShare 稳定但有延迟；PyTDX 实时但依赖服务器"
            )
            use_pytdx = "PyTDX" in data_source

            if use_pytdx:
                server_name = st.selectbox(
                    "选择服务器",
                    list(TDX_SERVERS.keys()),
                    help="选择响应最快的服务器，不同地区速度不同"
                )
        else:
            st.info("💡 安装 PyTDX 可获取实时数据:\n`pip install pytdx`")
            use_pytdx = False
            server_name = None

        st.markdown("---")

        # 常用股票
        stocks = {
            '600519': '贵州茅台',
            '000001': '平安银行',
            '300750': '宁德时代',
            '000858': '五粮液',
            '601318': '中国平安',
        }

        # 股票选择
        use_preset = st.checkbox("使用预设股票", value=True)
        if use_preset:
            selected = st.selectbox("选择股票", list(stocks.keys()),
                                    format_func=lambda x: f"{stocks[x]} ({x})")
            code = selected
            name = stocks[selected]
        else:
            code = st.text_input("股票代码", value="600519")
            name = st.text_input("股票名称", value="贵州茅台")

        # 时间范围
        st.subheader("📅 时间范围")
        days = st.select_slider("显示天数", options=[30, 60, 90, 120, 180, 250], value=120)

        # 指标选择
        st.subheader("📊 技术指标")
        show_macd = st.checkbox("MACD", value=True, help="趋势指标：DIF上穿DEA=买入信号(金叉)，下穿=卖出信号(死叉)")
        show_kdj = st.checkbox("KDJ", value=False, help="超买超卖指标：J>100=超买(可能回调)，J<0=超卖(可能反弹)")
        show_rsi = st.checkbox("RSI", value=False, help="相对强弱指标：RSI>70=超买，RSI<30=超卖")

        # 术语说明
        with st.expander("📖 术语说明"):
            st.markdown("""
**K线图 (蜡烛图)**
- 红色蜡烛 = 涨（收盘价 > 开盘价）
- 绿色蜡烛 = 跌（收盘价 < 开盘价）
- 上影线 = 最高价，下影线 = 最低价

**均线 MA (Moving Average)**
- MA5/10/20 = 5/10/20 日收盘价平均值
- 短期均线上穿长期均线 = 看涨信号

**MACD (异同移动平均线)**
- DIF (快线) = 12日均线 - 26日均线
- DEA (慢线) = DIF 的 9 日平均
- MACD柱 = (DIF - DEA) × 2
- 金叉：DIF 上穿 DEA → 买入
- 死叉：DIF 下穿 DEA → 卖出

**KDJ (随机指标)**
- K/D/J 三条线，范围 0-100
- J > 100 → 超买，可能回调
- J < 0 → 超卖，可能反弹

**RSI (相对强弱指数)**
- 范围 0-100
- RSI > 70 → 超买区（多头衰竭）
- RSI < 30 → 超卖区（空头衰竭）
            """)

        # 数据源对比
        with st.expander("📊 数据源对比"):
            st.markdown("""
| 特性 | AkShare | PyTDX |
|------|---------|-------|
| **实时性** | 延迟15-30分钟 | 几乎实时 |
| **稳定性** | ⭐⭐⭐⭐ | ⭐⭐⭐ |
| **数据源** | 东方财富网 | 通达信服务器 |
| **适用** | 日线分析 | 盘中盯盘 |
            """)

        st.markdown("---")
        if use_pytdx:
            st.caption(f"📡 数据源: PyTDX ({server_name})")
        else:
            st.caption("📡 数据源: 东方财富网 (via AkShare)")

    # 加载数据
    if code:
        with st.spinner("正在获取数据..."):
            if use_pytdx:
                df = get_stock_data_pytdx(code, days, server_name)
                # 获取实时报价
                quote = get_realtime_quote_pytdx(code, server_name)
            else:
                df = get_stock_data_akshare(code, days)
                quote = None

        if not df.empty:
            # 显示关键指标
            if quote and use_pytdx:
                # 实时数据
                price = quote['price']
                change = price - quote['last_close']
                pct = (change / quote['last_close']) * 100 if quote['last_close'] != 0 else 0

                col1, col2, col3, col4, col5 = st.columns(5)
                col1.metric("最新价", f"¥{price:.2f}", f"{change:+.2f} ({pct:+.2f}%)")
                col2.metric("开盘价", f"¥{quote['open']:.2f}")
                col3.metric("最高价", f"¥{quote['high']:.2f}")
                col4.metric("最低价", f"¥{quote['low']:.2f}")
                col5.metric("买一/卖一", f"{quote['bid1']:.2f} / {quote['ask1']:.2f}")

                # 显示更新时间
                st.caption(f"🕐 更新时间: {datetime.now().strftime('%H:%M:%S')} | 点击浏览器刷新获取最新数据")
            else:
                # 日线数据
                last = df.iloc[-1]
                prev = df.iloc[-2] if len(df) > 1 else last
                change = last['Close'] - prev['Close']
                pct = (change / prev['Close']) * 100 if prev['Close'] != 0 else 0

                col1, col2, col3, col4 = st.columns(4)
                col1.metric("收盘价", f"¥{last['Close']:.2f}", f"{change:+.2f} ({pct:+.2f}%)")
                col2.metric("开盘价", f"¥{last['Open']:.2f}")
                col3.metric("最高价", f"¥{last['High']:.2f}")
                col4.metric("最低价", f"¥{last['Low']:.2f}")

            # 绑制图表
            fig = create_chart(df, code, name, show_macd, show_kdj, show_rsi)
            st.plotly_chart(fig, use_container_width=True)

            # 数据表格
            with st.expander("📋 查看历史数据"):
                st.dataframe(df.sort_index(ascending=False), use_container_width=True)
        else:
            st.warning("未获取到数据，请检查股票代码是否正确")
    else:
        st.info("👈 请在左侧输入股票代码")


# ==================== 主程序路由 ====================
def main():
    """主程序：页面路由"""
    # 侧边栏页面选择
    with st.sidebar:
        st.title("📊 A股量化工具")
        page = st.radio(
            "选择功能",
            ["💼 我的持仓", "🎯 智能推荐", "📈 个股分析"],
            label_visibility="collapsed"
        )

    # 路由到对应页面
    if page == "💼 我的持仓":
        show_holdings_page()
    elif page == "🎯 智能推荐":
        show_recommendation_page()
    else:
        show_stock_analysis_page()


if __name__ == "__main__":
    main()
