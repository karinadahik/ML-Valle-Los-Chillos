import unittest

import numpy as np
import pandas as pd

from src.modeling.entrenar_fase_4b import E00
from src.modeling.optimizar_fase_4b_2 import (
    SEARCH_SIZE,
    frozen_splits,
    parameter_rows,
)


class OptimizationPhaseTests(unittest.TestCase):
    def test_parameter_sampler_is_reproducible_and_has_budget(self):
        first = parameter_rows()
        second = parameter_rows()
        self.assertEqual(first, second)
        self.assertEqual(len(first), SEARCH_SIZE)

    def test_frozen_splits_do_not_share_groups(self):
        frame = pd.DataFrame({
            "source": ["A"] * 20, "listing_id": [str(i) for i in range(20)],
            "grupo_preventivo_v2": [f"g{i // 2}" for i in range(20)],
            "price_usd": np.arange(100, 120),
        })
        folds = pd.DataFrame([
            {"source": "A", "listing_id": str(i), "fold": (i // 2) % 5 + 1,
             "grupo_preventivo_v2": f"g{i // 2}"}
            for i in range(20)
        ])
        splits = frozen_splits(frame, folds)
        self.assertEqual(len(splits), 5)
        for fit, valid in splits:
            self.assertTrue(set(frame.iloc[fit].grupo_preventivo_v2).isdisjoint(
                frame.iloc[valid].grupo_preventivo_v2))

    def test_log_target_inverse_returns_dollars(self):
        from src.modeling.optimizar_fase_4b_2 import estimator
        frame = pd.DataFrame({
            "construction_m2": [50, 60, 70], "land_m2": [None, None, None],
            "total_m2": [50, 60, 70], "bedrooms": [2, 3, 4], "bathrooms": [1, 1, 2],
            "half_bathrooms": [None] * 3, "parking": [1, 1, 2], "age_years": [None] * 3,
            "hoa_fee_usd": [None] * 3, "floors": [1, 1, 2], "property_condition": ["a"] * 3,
            "private_community": [0] * 3, "security": [1] * 3, "garden": [None] * 3,
        })
        model = estimator("RandomForest", E00, parameter_rows()[0], log_target=True)
        model.fit(frame[E00], pd.Series([1000., 2000., 3000.]))
        prediction = model.predict(frame[E00])
        self.assertTrue(np.isfinite(prediction).all())
        self.assertTrue((prediction > 0).all())


if __name__ == "__main__":
    unittest.main()
