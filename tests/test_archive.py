"""显式启用的 Binance 历史数据集成测试，只下载一个月的公开文件。"""

import os

import pytest

from cryptodata import download
from cryptodata.clean import clean_funding, clean_klines


@pytest.mark.skipif(os.environ.get("BINANCE_ARCHIVE_TEST") != "1",
                    reason="requires access to the public Binance archive")
@pytest.mark.parametrize("prefix,filename,parse,clean,rows", [
    ("klines/BTCUSDT/1d", "BTCUSDT-1d-2024-01.zip",
     download.parse_kline_csv, clean_klines, 31),
    ("fundingRate/BTCUSDT", "BTCUSDT-fundingRate-2024-01.zip",
     download.parse_funding_csv, clean_funding, 93),
])
def test_btcusdt_january_2024(tmp_path, prefix, filename, parse, clean, rows):
    directory = f"data/futures/um/monthly/{prefix}/"
    key = directory + filename
    _, files = download._list_prefix(directory)
    assert key in files
    # 临时空目录确保每次都会验证下载文件与上游校验和。
    raw = parse(download.fetch_verified(key, tmp_path))
    df, report = clean(raw, "BTCUSDT")
    assert len(df) == report.n_raw == rows
    assert report.n_invalid == report.n_duplicates == report.n_missing_days == 0
