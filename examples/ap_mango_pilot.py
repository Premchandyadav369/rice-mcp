"""End-to-end Andhra Pradesh Mango Pilot using AgriDataKit.

Demonstrates RICE's founding anti-waste workflow for a 3-acre Banganapalli Mango
orchard in Nuzvid, Eluru district, Andhra Pradesh:
1. Live hyperlocal weather + FAO-56 irrigation scheduling
2. Live ISRIC SoilGrids baseline + ICAR fertilizer plan
3. Ambient vs Cold-Chain post-harvest mandi net-realization comparison
4. Matching AP + Central post-harvest / drip subsidies
"""

from __future__ import annotations

import asyncio

from agridatakit import (
    calculate_fertilizer,
    compare_markets_net_profit,
    find_schemes,
    get_agri_advisory,
)


async def main() -> None:
    print("=== RICE Andhra Pradesh Mango Pilot (Nuzvid, 3 Acres) ===\n")

    advisory = await get_agri_advisory(
        crop="mango",
        location="Nuzvid",
        growth_stage="mid",
        area_acres=3.0,
        irrigation_method="drip",
        farm_id="AP-NUZVID-MANGO-01",
    )
    print(f"[Advisory] {advisory.data.localized_summary['en']}")
    print(f"[Telugu]   {advisory.data.localized_summary['te']}")
    print(f"[Source]   {advisory.provenance.source} (confidence={advisory.confidence.score})\n")

    fert = calculate_fertilizer(
        crop="mango", area_acres=3.0, soil_n_kg_ha=250, soil_p_kg_ha=14, soil_k_kg_ha=190
    )
    print("Fertilizer Plan (3 acres, Soil Health Card adjusted):")
    for p in fert.data.commercial_products:
        print(f"  - {p.product}: {p.total_kg} kg ({p.bags_50kg} bags) ~ ₹{int(p.estimated_cost_inr):,}")
    print()

    ambient = await compare_markets_net_profit(
        commodity="Mango", origin_location="Nuzvid", quantity_qtl=45.0, days_since_harvest=0.5, cold_chain=False
    )
    reefer = await compare_markets_net_profit(
        commodity="Mango", origin_location="Nuzvid", quantity_qtl=45.0, days_since_harvest=0.5, cold_chain=True
    )
    print(f"Post-Harvest Mandi Net Realization (45 qtl Banganapalli @ {ambient.data.ambient_temp_c}°C):")
    print(f"  Ambient Best:    {ambient.data.best_market} -> ₹{int(ambient.data.options[0].net_realization_inr):,} net (spoilage {ambient.data.options[0].spoilage_loss_pct}%)")
    print(f"  Cold-Chain Best: {reefer.data.best_market} -> ₹{int(reefer.data.options[0].net_realization_inr):,} net (spoilage {reefer.data.options[0].spoilage_loss_pct}%)")
    print(f"  Provenance Mode: {ambient.provenance.data_mode}\n")

    schemes = find_schemes(state="Andhra Pradesh", query="cold chain", farmer_land_acres=3.0)
    print("Post-Harvest Subsidy Schemes:")
    for s in schemes.data.schemes:
        print(f"  - {s.name}: {s.benefit_summary} ({s.official_url})")


if __name__ == "__main__":
    asyncio.run(main())
