"""High-level fluent Python SDK (`RiceSDK`) wrapping AgriDataKit engines,
Super-OS compliance/insurance/VRA calculators, and `agridatakit.plotting`.

Example:
    >>> from agridatakit import RiceSDK
    >>> rice = RiceSDK(hub="Palamaner", crop="Tomato", acres=2.4)
    >>> chart = rice.plot_vra_prescription()
    >>> eudr = rice.check_eudr_export()
"""

from __future__ import annotations

from typing import Any

from agridatakit.intelligence.economics import calculate_farm_profit
from agridatakit.intelligence.fertilizer import calculate_fertilizer
from agridatakit.intelligence.soil import analyze_soil
from agridatakit.intelligence.super_os import (
    audit_block_dmrv,
    export_ondc_catalog_item,
    simulate_iot_vpd_vra,
    trigger_parametric_insurance,
    verify_eudr_export_compliance,
    verify_seed_qr_and_bulk_basket,
)
from agridatakit.plotting import (
    RiceChart,
    plot_cluster_cashflow_stack,
    plot_mandi_net_waterfall,
    plot_parametric_risk_curve,
    plot_soil_health_radar,
    plot_vra_prescription_chart,
)


class RiceSDK:
    """Ergonomic Python client for farm-level agronomy, Super-OS & publication plotting."""

    def __init__(self, hub: str = "Palamaner", crop: str = "Tomato", acres: float = 2.4) -> None:
        self.hub = hub
        self.crop = crop
        self.acres = float(acres)

    def fertilizer_plan(self, soil_n_kg_ha: float | None = None) -> dict[str, Any]:
        return calculate_fertilizer(crop=self.crop, area_acres=self.acres, soil_n_kg_ha=soil_n_kg_ha).model_dump(mode="json")

    def soil_report(self, ph: float = 6.6, oc_pct: float = 0.72, n_kg_ha: float = 280.0) -> dict[str, Any]:
        return analyze_soil(ph=ph, organic_carbon_pct=oc_pct, nitrogen_kg_ha=n_kg_ha, location=self.hub).model_dump(mode="json")

    def farm_profit(self) -> dict[str, Any]:
        return calculate_farm_profit(crop=self.crop, area_acres=self.acres).model_dump(mode="json")

    def iot_vpd_vra(self, canopy_temp_c: float = 27.5, rh_pct: float = 81.0, leaf_wetness_hours: float = 7.0) -> dict[str, Any]:
        return simulate_iot_vpd_vra(
            crop=self.crop,
            acres=self.acres,
            canopy_temp_c=canopy_temp_c,
            relative_humidity_pct=rh_pct,
            leaf_wetness_hours=leaf_wetness_hours,
        ).model_dump(mode="json")

    def check_eudr_export(self, last_spray_date: str = "2026-12-10", harvest_date: str = "2026-12-24", phi_days: int = 7) -> dict[str, Any]:
        return verify_eudr_export_compliance(
            hub_name=self.hub,
            crop=self.crop,
            acres=self.acres,
            last_spray_date=last_spray_date,
            harvest_date=harvest_date,
            phi_days=phi_days,
        ).model_dump(mode="json")

    def trigger_parametric_claim(self, trigger_id: str = "dry_spell_12d", observed_value: float = 16.0) -> dict[str, Any]:
        return trigger_parametric_insurance(
            hub_name=self.hub,
            crop=self.crop,
            acres=self.acres,
            trigger_id=trigger_id,
            observed_value=observed_value,
        ).model_dump(mode="json")

    def verify_seed_qr(self, batch_code: str = "CIBRC-2026-TM84", prefer_bio_first: bool = True) -> dict[str, Any]:
        return verify_seed_qr_and_bulk_basket(
            batch_code=batch_code,
            crop=self.crop,
            acres=self.acres,
            prefer_bio_first=prefer_bio_first,
        ).model_dump(mode="json")

    def audit_carbon_dmrv(self, block_acres: float = 30.0) -> dict[str, Any]:
        return audit_block_dmrv(location=self.hub, block_acres=block_acres, crop=self.crop).model_dump(mode="json")

    def export_ondc_lot(self, quantity_qtl: float = 30.0, unit_price_inr_per_qtl: float = 3120.0) -> dict[str, Any]:
        return export_ondc_catalog_item(
            commodity=self.crop,
            origin_location=self.hub,
            quantity_qtl=quantity_qtl,
            unit_price_inr_per_qtl=unit_price_inr_per_qtl,
        ).model_dump(mode="json")

    # Plotting Helpers
    def plot_soil_radar(
        self,
        ph: float = 6.6,
        organic_carbon_pct: float = 0.72,
        nitrogen_kg_ha: float = 280.0,
        phosphorus_kg_ha: float = 24.0,
        potassium_kg_ha: float = 210.0,
        moisture_pct: float = 28.0,
    ) -> RiceChart:
        return plot_soil_health_radar(
            ph=ph,
            organic_carbon_pct=organic_carbon_pct,
            nitrogen_kg_ha=nitrogen_kg_ha,
            phosphorus_kg_ha=phosphorus_kg_ha,
            potassium_kg_ha=potassium_kg_ha,
            moisture_pct=moisture_pct,
            location=self.hub,
        )

    def plot_mandi_waterfall(self, gross_modal_inr_qtl: float = 3120.0, transport_inr_qtl: float = 240.0) -> RiceChart:
        return plot_mandi_net_waterfall(
            commodity=self.crop,
            gross_modal_inr_qtl=gross_modal_inr_qtl,
            transport_inr_qtl=transport_inr_qtl,
        )

    def plot_vra_prescription(self, canopy_temp_c: float = 27.5, rh_pct: float = 82.0) -> RiceChart:
        return plot_vra_prescription_chart(
            crop=self.crop,
            acres=self.acres,
            canopy_temp_c=canopy_temp_c,
            relative_humidity_pct=rh_pct,
        )

    def plot_cluster_cashflows(self, scale_acres: int = 30) -> RiceChart:
        return plot_cluster_cashflow_stack(scale_acres=scale_acres)

    def plot_parametric_curve(self, trigger_id: str = "dry_spell_12d") -> RiceChart:
        return plot_parametric_risk_curve(trigger_id=trigger_id, acres=self.acres)

    def full_farm_dossier(self) -> dict[str, Any]:
        """Generate a unified end-to-end farm dossier (IoT VRA + Seed QR + EUDR + Parametric + Carbon)."""
        return {
            "hub": self.hub,
            "crop": self.crop,
            "acres": self.acres,
            "iot_vra": self.iot_vpd_vra()["data"],
            "seed_qr": self.verify_seed_qr()["data"],
            "eudr_export": self.check_eudr_export()["data"],
            "parametric_cover": self.trigger_parametric_claim()["data"],
            "carbon_dmrv": self.audit_carbon_dmrv()["data"],
        }


__all__ = ["RiceSDK"]
