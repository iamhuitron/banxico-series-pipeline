import pytest
from banxico_etl.extract import BanxicoExtractor
from banxico_etl.transform import MacroTransformer
from banxico_etl.load import MacroStorage
from banxico_etl.analytics import MacroAnalytics

def test_extract_sample_data():
    extractor = BanxicoExtractor()
    dataset = extractor.get_sample_historical_dataset()
    
    assert "SF43718" in dataset
    assert "SF43783" in dataset
    assert "SP68257" in dataset
    assert "SP1" in dataset
    assert len(dataset["SF43718"]) > 300

def test_transform_and_align():
    extractor = BanxicoExtractor()
    dataset = extractor.get_sample_historical_dataset()
    indicators = MacroTransformer.align_and_harmonize_series(dataset)
    
    assert len(indicators) > 300
    first = indicators[0]
    assert first.usd_mxn_fix is not None
    assert first.tiie_28d is not None
    assert first.tasa_real is not None

def test_load_and_analytics(tmp_path):
    storage = MacroStorage(base_dir=str(tmp_path / "lake"))
    extractor = BanxicoExtractor()
    dataset = extractor.get_sample_historical_dataset()
    indicators = MacroTransformer.align_and_harmonize_series(dataset)
    
    count = storage.save_indicators(indicators)
    assert count == len(indicators)

    analytics = MacroAnalytics(storage.con)
    latest = analytics.get_latest_indicators()
    assert latest["usd_mxn_fix"] is not None
    assert latest["tiie_28d"] is not None
    assert latest["tasa_real"] is not None

    stats = analytics.get_summary_statistics()
    assert stats["num_observaciones"] == count
    assert stats["usd_min"] < stats["usd_max"]

    storage.close()

def test_series_catalog_metadata():
    assert BanxicoExtractor.is_cataloged_series("SF43718") is True
    assert BanxicoExtractor.is_cataloged_series("INVALID_CODE") is False
    assert BanxicoExtractor.get_series_description("SF43718") == "Tipo de cambio FIX (USD/MXN)"
    assert BanxicoExtractor.get_series_description("UNKNOWN") is None


def test_incremental_load_preserves_parquet_history(tmp_path):
    import pyarrow.parquet as pq
    from banxico_etl.models import MacroEconomicIndicator

    lake = tmp_path / "lake"
    storage = MacroStorage(base_dir=str(lake))
    try:
        day1 = MacroEconomicIndicator("2026-01-01", 2026, 1, 19.5, 10.0, 8.2, 134.0, 4.1, 5.9)
        day2 = MacroEconomicIndicator("2026-01-02", 2026, 1, 19.6, 10.0, 8.2, 134.0, 4.1, 5.9)
        storage.save_indicators([day1])
        storage.save_indicators([day2])

        table = pq.read_table(lake / "macro_indicators.parquet")
        assert table.num_rows == 2

        analytics = MacroAnalytics(storage.con)
        monthly = analytics.get_monthly_aggregates()
        assert len(monthly) == 1
        assert monthly[0]["usd_promedio"] == 19.55
    finally:
        storage.close()


def test_correlation_matrix_returns_zero_instead_of_nan(tmp_path):
    import math
    from banxico_etl.models import MacroEconomicIndicator

    storage = MacroStorage(base_dir=str(tmp_path / "lake"))
    try:
        storage.save_indicators([MacroEconomicIndicator("2026-01-01", 2026, 1, 19.5, 10.0, 8.2, 134.0, 4.1, 5.9)])
        corr = MacroAnalytics(storage.con).get_correlation_matrix()
        assert all(v == 0.0 and not math.isnan(v) for v in corr.values())
    finally:
        storage.close()

