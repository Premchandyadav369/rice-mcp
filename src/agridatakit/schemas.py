"""Standardized schemas and provenance envelopes for RICE & AgriDataKit."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")

DataMode = Literal[
    "live_api",
    "computed_from_live",
    "computed_from_user_input",
    "curated_dataset",
    "reference_fallback",
    "hybrid",
]
ConfidenceLevel = Literal["high", "medium", "low"]


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Provenance(BaseModel):
    """Explicit source, freshness, coverage, and licensing metadata."""

    source: str = Field(..., description="Primary data source or agronomic methodology.")
    source_urls: list[str] = Field(default_factory=list)
    data_mode: DataMode = Field(
        ...,
        description="Whether data came from a live API, user input, curated dataset, or fallback.",
    )
    retrieved_at: str = Field(default_factory=utc_now_iso)
    geographic_coverage: str = Field(
        ..., description="Spatial resolution or region covered by this result."
    )
    freshness: str = Field(..., description="Data recency or dataset verification date.")
    attribution: str = Field(
        default="", description="Required attribution or usage-license note."
    )


class Confidence(BaseModel):
    """Transparent uncertainty estimate for agricultural decisions."""

    level: ConfidenceLevel
    score: float = Field(..., ge=0.0, le=1.0)
    rationale: str


class ToolEnvelope(BaseModel, Generic[T]):
    """Standard wrapper returned by every AgriDataKit / RICE MCP tool."""

    tool: str
    status: Literal["ok", "partial", "error"] = "ok"
    data: T
    provenance: Provenance
    confidence: Confidence
    limitations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class GeoPoint(BaseModel):
    """Resolved agricultural coordinate and administrative hierarchy."""

    name: str
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    district: str | None = None
    state: str | None = None
    country: str = "India"
    elevation_m: float | None = None
    timezone: str = "Asia/Kolkata"
    agro_climatic_zone: str | None = None
    resolution_source: str = "gazetteer"


class CurrentWeather(BaseModel):
    time: str
    temperature_c: float
    relative_humidity_pct: float
    precipitation_mm: float
    wind_speed_kmh: float
    weather_code: int
    weather_summary: str


class DailyForecastDay(BaseModel):
    date: str
    temp_max_c: float
    temp_min_c: float
    precipitation_mm: float
    et0_mm: float | None = None
    wind_speed_max_kmh: float | None = None
    weather_code: int | None = None
    weather_summary: str | None = None


class OpenWeatherCrossCheck(BaseModel):
    station_name: str
    temperature_c: float
    feels_like_c: float
    humidity_pct: float
    pressure_hpa: float
    wind_speed_kmh: float
    description: str
    temp_delta_vs_open_meteo_c: float | None = None


class SprayWindowReport(BaseModel):
    location: GeoPoint
    temperature_c: float
    feels_like_c: float
    humidity_pct: float
    wind_speed_kmh: float
    pressure_hpa: float
    aqi_index_1_to_5: int | None = None
    aqi_label: str | None = None
    pm2_5_ug_m3: float | None = None
    ozone_ug_m3: float | None = None
    spray_suitability: Literal["Good", "Caution", "Avoid Spraying"]
    spray_reasons: list[str]
    best_spray_hours_note: str


class CropDoctorDifferential(BaseModel):
    condition: str
    category: Literal["Fungal", "Bacterial", "Viral", "Pest", "Nutrient Deficiency", "Abiotic Stress", "Other"]
    likelihood: Literal["High", "Moderate", "Low"]
    matching_clues: list[str]
    cultural_and_ipm_actions: list[str]


class CropDoctorReport(BaseModel):
    crop: str
    location: GeoPoint | None = None
    weather_context: str | None = None
    symptoms_reported: str
    differentials: list[CropDoctorDifferential]
    immediate_field_checks: list[str]
    escalation_guidance: str
    model_used: str


class AgentAnswerReport(BaseModel):
    question: str
    language: str
    answer: str
    tools_invoked: list[str]
    verified_facts: list[dict[str, str]] = Field(default_factory=list)
    safety_alerts: list[str] = Field(default_factory=list)
    model_used: str


class WeatherReport(BaseModel):
    location: GeoPoint
    current: CurrentWeather
    daily_forecast: list[DailyForecastDay]
    soil_moisture_top_m3m3: float | None = None
    soil_moisture_root_m3m3: float | None = None
    soil_temperature_6cm_c: float | None = None
    openweather_crosscheck: OpenWeatherCrossCheck | None = None
    agro_alerts: list[str] = Field(default_factory=list)


class RainfallSummary(BaseModel):
    location: GeoPoint
    historical_start: str
    historical_end: str
    historical_total_mm: float
    historical_rainy_days: int
    historical_max_daily_mm: float
    forecast_days: int
    forecast_total_mm: float
    daily_history: list[dict[str, float | str]] = Field(default_factory=list)
    daily_forecast: list[dict[str, float | str]] = Field(default_factory=list)
    rainfall_outlook: str


class SoilLayerSample(BaseModel):
    ph: float | None = None
    organic_carbon_pct: float | None = None
    total_nitrogen_g_per_kg: float | None = None
    clay_pct: float | None = None
    sand_pct: float | None = None
    silt_pct: float | None = None
    usda_texture: str | None = None


class SoilProfileResult(BaseModel):
    location: GeoPoint
    sampled_latitude: float
    sampled_longitude: float
    used_rural_offset: bool = False
    depth_0_5cm: SoilLayerSample
    depth_5_15cm: SoilLayerSample | None = None
    interpretation_notes: list[str] = Field(default_factory=list)


class SoilParameterAssessment(BaseModel):
    parameter: str
    value: float
    unit: str
    rating: str
    optimal_range: str
    note: str


class SoilAnalysisReport(BaseModel):
    location: GeoPoint | None = None
    soil_texture: str | None = None
    overall_health_score: float = Field(..., ge=0.0, le=100.0)
    overall_rating: Literal["Good", "Moderate", "Needs Improvement"]
    assessments: list[SoilParameterAssessment]
    amendments: list[str]
    suitable_crop_groups: list[str]
    soilgrids_baseline_used: bool = False


class CropProfile(BaseModel):
    crop_id: str
    name: str
    local_names: dict[str, str] = Field(default_factory=dict)
    category: str
    seasons: list[str]
    duration_days_min: int
    duration_days_max: int
    optimal_temp_c: tuple[float, float]
    optimal_ph: tuple[float, float]
    water_requirement_mm: tuple[float, float]
    preferred_textures: list[str]
    recommended_npk_kg_per_ha: dict[str, float]
    kc_stages: dict[str, float]
    typical_yield_qtl_per_acre: tuple[float, float]
    typical_cost_inr_per_acre: float
    reference_price_inr_per_qtl: float
    shelf_life_days_ambient: float
    spoilage_rate_pct_per_day_30c: float
    major_states: list[str]
    notes: str


class CropRecommendationItem(BaseModel):
    crop_id: str
    crop_name: str
    local_names: dict[str, str]
    suitability_score: float = Field(..., ge=0.0, le=100.0)
    suitability_band: Literal["Highly Suitable", "Moderately Suitable", "Marginal"]
    factor_scores: dict[str, float]
    expected_yield_qtl_per_acre: tuple[float, float]
    estimated_net_profit_inr_per_acre: float
    reasons: list[str]
    risks: list[str]


class CropRecommendationReport(BaseModel):
    location: GeoPoint | None = None
    season: str
    irrigation_available: bool
    recommendations: list[CropRecommendationItem]


class FertilizerProductDose(BaseModel):
    product: str
    nutrient_supplied: str
    kg_per_acre: float
    total_kg: float
    bags_50kg: float
    estimated_cost_inr: float


class FertilizerPlan(BaseModel):
    crop_name: str
    area_acres: float
    soil_adjustment_factors: dict[str, float]
    target_npk_kg_per_acre: dict[str, float]
    total_npk_kg: dict[str, float]
    commercial_products: list[FertilizerProductDose]
    organic_recommendation: str
    split_schedule: list[str]
    total_estimated_cost_inr: float


class IrrigationAdvice(BaseModel):
    location: GeoPoint
    crop_name: str
    growth_stage: str
    area_acres: float
    irrigation_method: str
    kc_used: float
    et0_next_3d_mm: float
    etc_next_3d_mm: float
    expected_effective_rain_3d_mm: float
    net_irrigation_needed_mm: float
    gross_irrigation_needed_mm: float
    water_volume_liters_total: float
    soil_moisture_top_m3m3: float | None = None
    action: Literal["Irrigate Now", "Schedule Within 48h", "Hold Irrigation (Rain/Moisture Sufficient)"]
    rationale: str
    water_saving_tip: str


class MandiPriceRecord(BaseModel):
    commodity: str
    variety: str
    market: str
    district: str
    state: str
    arrival_date: str
    min_price_inr_per_qtl: float
    modal_price_inr_per_qtl: float
    max_price_inr_per_qtl: float
    latitude: float | None = None
    longitude: float | None = None
    source_type: Literal["live_agmarknet", "reference_mandi_dataset"] = "reference_mandi_dataset"


class MandiPriceReport(BaseModel):
    commodity: str
    state_filter: str | None = None
    records: list[MandiPriceRecord]
    summary_min_inr_per_qtl: float | None = None
    summary_avg_modal_inr_per_qtl: float | None = None
    summary_max_inr_per_qtl: float | None = None


class MarketNetRealizationOption(BaseModel):
    market: str
    district: str
    state: str
    modal_price_inr_per_qtl: float
    distance_km_road: float
    estimated_transit_hours: float
    spoilage_loss_pct: float
    sellable_quantity_qtl: float
    gross_revenue_inr: float
    transport_cost_inr: float
    mandi_commission_and_handling_inr: float
    net_realization_inr: float
    net_inr_per_qtl: float
    recommendation_note: str


class PostHarvestComparisonReport(BaseModel):
    origin: GeoPoint
    commodity: str
    quantity_qtl: float
    ambient_temp_c: float
    days_since_harvest: float
    best_market: str
    net_gain_vs_nearest_inr: float
    spoilage_risk_level: Literal["Low", "Moderate", "High", "Critical"]
    options: list[MarketNetRealizationOption]
    post_harvest_actions: list[str]


class FarmProfitReport(BaseModel):
    crop_name: str
    area_acres: float
    cost_breakdown_inr: dict[str, float]
    total_cost_inr: float
    price_inr_per_qtl: float
    scenarios: dict[str, dict[str, float]]
    breakeven_yield_qtl_per_acre: float
    breakeven_price_inr_per_qtl: float


class SchemeRecord(BaseModel):
    scheme_id: str
    name: str
    level: Literal["Central", "State"]
    state: str
    category: str
    benefit_summary: str
    eligibility: list[str]
    documents_required: list[str]
    official_url: str
    last_verified: str


class SchemeSearchReport(BaseModel):
    state: str
    query: str | None = None
    farmer_land_acres: float | None = None
    schemes: list[SchemeRecord]


class AgriAdvisoryReport(BaseModel):
    farm_id: str
    location: GeoPoint
    crop_name: str
    growth_stage: str
    area_acres: float
    weather_snapshot: CurrentWeather
    weather_risks: list[str]
    irrigation_action: str
    irrigation_net_mm: float
    soil_summary: str
    fertilizer_cost_estimate_inr: float | None = None
    market_summary: str
    priority_actions: list[str]
    localized_summary: dict[str, str] = Field(default_factory=dict)
