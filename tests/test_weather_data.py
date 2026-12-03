import unittest
import pandas as pd
from weather_data import incident_hour, rolling_weather, risk_multiplier, enrich

class WeatherTests(unittest.TestCase):
    def test_local_to_utc(self):
        t = incident_hour(pd.Series(["2026-10-25 09:35:00", "2026-11-01 01:35:00",
                                    "2026-11-01 09:35:00"]))
        self.assertEqual(t.dt.hour.tolist(), [13,5,14])

    def test_prior_window(self):
        idx = pd.date_range("2026-11-01", periods=26, freq="h", tz="UTC")
        h = pd.DataFrame({"temperature_2m":5., "precipitation":0., "snowfall":0.}, index=idx)
        h.loc[idx[-1], "precipitation"] = 100.
        r = rolling_weather(h)
        self.assertEqual(r.iloc[-2].weather_precip_mm, 0.)
        self.assertEqual(r.iloc[-1].weather_precip_mm, 100.)
        self.assertTrue(pd.isna(r.iloc[22].weather_precip_mm))

    def test_risk(self):
        def risk(lo,hi,p,s):
            return risk_multiplier(dict(weather_temp_min_c=lo,weather_temp_max_c=hi,
                                        weather_precip_mm=p,weather_snow_cm=s))
        self.assertEqual([risk(5,10,0,0),risk(5,10,1,0),risk(5,10,10,0),
                          risk(-4,-1,0,0),risk(-4,2,0,0),risk(-4,2,1,1)],
                         [1.,1.1,1.2,1.3,1.4,1.5])

    def test_enrich_offline(self):
        df = pd.DataFrame([dict(unique_key="1",borough="Bronx",created_date="2026-11-02 09:30",
            severity=4.,weather=1.2,impact=1.6,complaints=.27,accessibility=1.3,
            priority_score=7.97,priority_tier="High")])
        def fake(point,start,end,cache):
            idx = pd.date_range(str(start), pd.Timestamp(end)+pd.Timedelta(hours=23),freq="h",tz="UTC")
            return pd.DataFrame({"temperature_2m":5.,"precipitation":0.,"snowfall":0.},index=idx), {}
        out,_ = enrich(df,"unused",fetcher=fake)
        self.assertEqual(out.weather.iloc[0],1.)
        self.assertEqual(out.weather_seasonal.iloc[0],1.2)
        self.assertEqual(out.priority_score.iloc[0],7.17)
        self.assertEqual(out.priority_tier.iloc[0],"Medium")

if __name__ == "__main__":
    unittest.main()
