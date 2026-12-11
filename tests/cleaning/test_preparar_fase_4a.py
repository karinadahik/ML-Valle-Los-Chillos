import unittest

import pandas as pd

from src.cleaning.preparar_fase_4a import (
    build_preventive_groups,
    clean_numeric,
    E0,
    partition_digest,
    propose_partition,
)


class Phase4ATests(unittest.TestCase):
    def test_cleaning_keeps_plausible_outlier_and_excludes_unverified_prices(self):
        frame = pd.DataFrame([
            {"source": "Plusvalía", "listing_id": "1", "price_usd": 3675000,
             "property_type": "casa", "construction_m2": 100, "total_m2": 200,
             "hoa_fee_usd": 0},
            {"source": "Plusvalía", "listing_id": "2", "price_usd": 1,
             "property_type": "casa", "construction_m2": 100, "total_m2": 200,
             "hoa_fee_usd": 10},
        ])
        kept, exclusions, changes = clean_numeric(frame)
        self.assertEqual(list(kept.listing_id), ["1"])
        self.assertEqual(len(exclusions), 1)
        self.assertEqual(changes["hoa_fee_cero_a_nulo"], 1)
        self.assertTrue(pd.isna(kept.iloc[0].hoa_fee_usd))

    def test_preventive_groups_do_not_claim_confirmed_duplicates(self):
        frame = pd.DataFrame([
            {"source": "Plusvalía", "listing_id": "1", "price_usd": 100,
             "property_type": "casa", "sector": None, "parish": "Conocoto", "location": "Conocoto",
             "construction_m2": 100, "land_m2": None, "total_m2": 100, "bedrooms": 2,
             "bathrooms": 1, "half_bathrooms": None, "parking": 1, "floors": 1,
             "age_years": None, "hoa_fee_usd": None, "property_condition": None,
             "title": "Casa A", "description": "Casa A", "private_community": None,
             "security": None, "garden": None},
            {"source": "iCasas", "listing_id": "2", "price_usd": 100,
             "property_type": "casa", "sector": None, "parish": "Conocoto", "location": "Conocoto",
             "construction_m2": 100, "land_m2": None, "total_m2": 100, "bedrooms": 2,
             "bathrooms": 1, "half_bathrooms": None, "parking": 1, "floors": 1,
             "age_years": None, "hoa_fee_usd": None, "property_condition": None,
             "title": "Casa B", "description": "Casa B", "private_community": None,
             "security": None, "garden": None},
        ])
        result, records, summary = build_preventive_groups(frame)
        self.assertEqual(len(result), 2)
        self.assertEqual(summary["duplicados_confirmados"], 0)
        self.assertEqual(result["grupo_preventivo_v2"].nunique(), 2)

    def test_partition_proposal_is_reproducible_and_group_safe(self):
        frame = pd.DataFrame({
            "source": ["A"] * 8, "listing_id": [str(i) for i in range(8)],
            "grupo_preventivo_v2": ["g1", "g1", "g2", "g2", "g3", "g3", "g4", "g4"],
        })
        first = propose_partition(frame)
        second = propose_partition(frame)
        self.assertEqual(first["training_digest"], second["training_digest"])
        self.assertEqual(first["test_digest"], second["test_digest"])
        self.assertTrue(set(frame.iloc[first["training_indices"]].grupo_preventivo_v2).isdisjoint(
            frame.iloc[first["test_indices"]].grupo_preventivo_v2))
        self.assertEqual(partition_digest(frame, first["training_indices"]), first["training_digest"])
        self.assertFalse(first["aprobada"])

    def test_experiments_do_not_duplicate_territorial_representations(self):
        from src.cleaning.preparar_fase_4a import build_outputs
        # La comprobación de la especificación se realiza sobre el artefacto
        # producido por la fase; no ejecuta ninguna partición.
        _, _, protocol = build_outputs("/tmp/fase_4a_test_outputs")
        for name in ("E1", "E2", "E3", "E4"):
            columns = protocol["experimentos"][name]
            self.assertFalse({"parish", "parroquia_final"} <= set(columns))
            self.assertFalse({"sector", "sector_final"} <= set(columns))


if __name__ == "__main__":
    unittest.main()
