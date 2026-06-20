"""
stock_data_source — 股票数据源统一接口

跨项目复用，支持 pytdx、mock 等多种驱动。
"""
from .interface import (
    StockDataSource, DataSourceError,
    Quote, Bar, Xdxr,
)
