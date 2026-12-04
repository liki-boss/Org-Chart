"""Dataset settings. Changing a seed or rate changes every generated record."""
import datetime as dt

TODAY = dt.date(2026, 11, 30)

CONFIGS = {
    # the dataset shown in the app; split into train/test companies downstream
    "main": dict(seed=20261130, n_companies=520, coverage=(0.82, 1.0), noise=1.0, bio_rate=0.22,
                 dept_rate=0.6, loc_rate=0.8, start_rate=0.7, dup_rate=0.015, former_rate=0.025,
                 board_prob=0.65, affinity_shift=False),
    # distribution-shift stress set: never used for fitting or calibration
    "stress": dict(seed=424242, n_companies=120, coverage=(0.6, 0.88), noise=2.0, bio_rate=0.12,
                   dept_rate=0.4, loc_rate=0.6, start_rate=0.5, dup_rate=0.03, former_rate=0.05,
                   board_prob=0.8, affinity_shift=True, dialect=True),
}
