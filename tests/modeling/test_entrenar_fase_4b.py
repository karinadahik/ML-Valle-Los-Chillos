import unittest

import numpy as np
import pandas as pd

from src.modeling.entrenar_fase_4b import (
    E00,
    build_folds,
    build_partition,
    make_model,
)


class Phase4BTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({
            "source": ["A"] * 20, "listing_id": [str(i) for i in range(20)],
            "grupo_preventivo_v2": [f"g{i // 2}" for i in range(20)],
            "price_usd": np.arange(100, 120), "construction_m2": np.arange(50, 70),
            "land_m2": np.nan, "total_m2": np.arange(50, 70), "bedrooms": 2,
            "bathrooms": 1, "half_bathrooms": np.nan, "parking": 1,
            "age_years": np.nan, "hoa_fee_usd": np.nan, "floors": 1,
            "property_condition": "bueno", "private_community": 0,
            "security": 1, "garden": np.nan, "parish": ["A", "B"] * 10,
            "sector": ["S1", "S2"] * 10,
        })

    def test_partition_and_folds_keep_groups_separate(self):
        train, test = build_partition(self.frame)
        self.assertEqual(set(train) & set(test), set())
        self.assertTrue(set(self.frame.iloc[train].grupo_preventivo_v2).isdisjoint(
            self.frame.iloc[test].grupo_preventivo_v2))
        folds, train_frame = build_folds(self.frame, train)
        self.assertEqual(len(folds), len(train))
        self.assertEqual(folds.fold.nunique(), 5)
        self.assertTrue(folds.groupby("fold").size().min() > 0)

    def test_preprocessor_handles_unseen_category(self):
        model = make_model("RandomForest", E00)
        train = self.frame.iloc[:8]
        valid = self.frame.iloc[18:].copy()
        valid["property_condition"] = "categoria_nueva"
        model.fit(train[E00], train.price_usd)
        prediction = model.predict(valid[E00])
        self.assertEqual(len(prediction), 2)
        self.assertTrue(np.isfinite(prediction).all())


if __name__ == "__main__":
    unittest.main()
