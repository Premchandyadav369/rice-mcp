"""ILLUSTRATIVE PLACEHOLDER mandi prices. These prices are INVENTED. They are not real market data.

Every price in this file was written from model memory. No record corresponds to a real auction
on a real date, and none could be verified. They exist only so the market-comparison tools can
show how the arithmetic works (transport, commission, spoilage) when no live AGMARKNET feed is
available. They must never be shown to a farmer as a price to act on.

On 2026-12-05 real recent prices were looked for and could not be reached from the machine the
check ran on: agmarknet.gov.in answered HTTP 403, api.data.gov.in refuses connections, and the
e-NAM trade-data pages (enam.gov.in/web/dashboard/trade-data and its Ajax endpoints) returned the
site's 404 page. So the records stay, relabelled as placeholders.

What WAS checked: market coordinates. 33 of the 37 markets (26 towns) were compared with the
Open-Meteo geocoder (GeoNames); all were within 4 km of the town centre. The two Hyderabad and two
Bengaluru markets were not checked. One district label was wrong
(Ravulapalem is in Dr. B.R. Ambedkar Konaseema district, not East Godavari) and was fixed.
See `MANDI_VERIFICATION` at the bottom of this module.
"""

from __future__ import annotations

from agridatakit.datasets.verification import VerificationRecord, record
from agridatakit.schemas import MandiPriceRecord

#: Shown wherever a record's date is printed. These records have no real date.
PLACEHOLDER_MANDI_DATE = "no date - illustrative placeholder, not a real price"

PLACEHOLDER_PRICE_WARNING = (
    "ILLUSTRATIVE PLACEHOLDER PRICES - NOT REAL MARKET DATA. These mandi prices were invented for demonstration and "
    "were never checked against any market. Do not sell, hold or transport produce on the basis of these numbers; "
    "ask the market yard, a commission agent or the e-NAM / AGMARKNET portal for today's price."
)

# Old names, kept because other modules import them. They do not make the data "reference" data.
REFERENCE_MANDI_DATE = PLACEHOLDER_MANDI_DATE

ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS: list[MandiPriceRecord] = [
    # --- MANGO (Andhra Pradesh & South India regional corridors) ---
    MandiPriceRecord(
        commodity="Mango",
        variety="Banganapalli",
        market="Nuzvid Fruit Market",
        district="Eluru",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=3200.0,
        modal_price_inr_per_qtl=4100.0,
        max_price_inr_per_qtl=5000.0,
        latitude=16.7880,
        longitude=80.8460,
    ),
    MandiPriceRecord(
        commodity="Mango",
        variety="Banganapalli",
        market="Vijayawada Nunna Mango Yard",
        district="NTR",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=3800.0,
        modal_price_inr_per_qtl=4950.0,
        max_price_inr_per_qtl=6100.0,
        latitude=16.5710,
        longitude=80.6840,
    ),
    MandiPriceRecord(
        commodity="Mango",
        variety="Banganapalli",
        market="Guntur Fruit Market",
        district="Guntur",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=3600.0,
        modal_price_inr_per_qtl=4650.0,
        max_price_inr_per_qtl=5600.0,
        latitude=16.3067,
        longitude=80.4365,
    ),
    MandiPriceRecord(
        commodity="Mango",
        variety="Banganapalli",
        market="Hyderabad Gaddiannaram Fruit Market",
        district="Hyderabad",
        state="Telangana",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=4800.0,
        modal_price_inr_per_qtl=6100.0,
        max_price_inr_per_qtl=7400.0,
        latitude=17.3670,
        longitude=78.5240,
    ),
    MandiPriceRecord(
        commodity="Mango",
        variety="Totapuri",
        market="Chittoor Mango Market",
        district="Chittoor",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=2200.0,
        modal_price_inr_per_qtl=3100.0,
        max_price_inr_per_qtl=3900.0,
        latitude=13.2172,
        longitude=79.1003,
    ),
    MandiPriceRecord(
        commodity="Mango",
        variety="Banganapalli",
        market="Chennai Koyambedu Wholesale Market",
        district="Chennai",
        state="Tamil Nadu",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=5000.0,
        modal_price_inr_per_qtl=6300.0,
        max_price_inr_per_qtl=7600.0,
        latitude=13.0694,
        longitude=80.1948,
    ),
    MandiPriceRecord(
        commodity="Mango",
        variety="Banganapalli",
        market="Bengaluru Binny Mill Fruit Market",
        district="Bengaluru Urban",
        state="Karnataka",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=4900.0,
        modal_price_inr_per_qtl=6050.0,
        max_price_inr_per_qtl=7200.0,
        latitude=12.9716,
        longitude=77.5750,
    ),
    # --- TOMATO ---
    MandiPriceRecord(
        commodity="Tomato",
        variety="Hybrid",
        market="Madanapalle Tomato Market",
        district="Annamayya",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1300.0,
        modal_price_inr_per_qtl=1900.0,
        max_price_inr_per_qtl=2500.0,
        latitude=13.5503,
        longitude=78.5029,
    ),
    MandiPriceRecord(
        commodity="Tomato",
        variety="Hybrid",
        market="Vijayawada Rythu Bazaar Wholesale",
        district="NTR",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1700.0,
        modal_price_inr_per_qtl=2350.0,
        max_price_inr_per_qtl=2900.0,
        latitude=16.5062,
        longitude=80.6480,
    ),
    MandiPriceRecord(
        commodity="Tomato",
        variety="Hybrid",
        market="Kurnool Market Yard",
        district="Kurnool",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1450.0,
        modal_price_inr_per_qtl=2050.0,
        max_price_inr_per_qtl=2600.0,
        latitude=15.8281,
        longitude=78.0373,
    ),
    MandiPriceRecord(
        commodity="Tomato",
        variety="Hybrid",
        market="Bengaluru KR Market",
        district="Bengaluru Urban",
        state="Karnataka",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=2000.0,
        modal_price_inr_per_qtl=2700.0,
        max_price_inr_per_qtl=3300.0,
        latitude=12.9634,
        longitude=77.5764,
    ),
    MandiPriceRecord(
        commodity="Tomato",
        variety="Hybrid",
        market="Hyderabad Bowenpally Market",
        district="Hyderabad",
        state="Telangana",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1850.0,
        modal_price_inr_per_qtl=2550.0,
        max_price_inr_per_qtl=3100.0,
        latitude=17.4680,
        longitude=78.4770,
    ),
    # --- PADDY ---
    MandiPriceRecord(
        commodity="Paddy",
        variety="BPT-5204 (Samba Masuri)",
        market="Tenali AMC",
        district="Guntur",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=2250.0,
        modal_price_inr_per_qtl=2480.0,
        max_price_inr_per_qtl=2650.0,
        latitude=16.2428,
        longitude=80.6400,
    ),
    MandiPriceRecord(
        commodity="Paddy",
        variety="MTU-1010",
        market="Eluru AMC",
        district="Eluru",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=2180.0,
        modal_price_inr_per_qtl=2320.0,
        max_price_inr_per_qtl=2450.0,
        latitude=16.7107,
        longitude=81.0952,
    ),
    MandiPriceRecord(
        commodity="Paddy",
        variety="BPT-5204",
        market="Nellore AMC",
        district="SPSR Nellore",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=2300.0,
        modal_price_inr_per_qtl=2520.0,
        max_price_inr_per_qtl=2700.0,
        latitude=14.4426,
        longitude=79.9865,
    ),
    MandiPriceRecord(
        commodity="Paddy",
        variety="Common",
        market="Ludhiana Grain Market",
        district="Ludhiana",
        state="Punjab",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=2300.0,
        modal_price_inr_per_qtl=2340.0,
        max_price_inr_per_qtl=2400.0,
        latitude=30.9010,
        longitude=75.8573,
    ),
    # --- CHILLI ---
    MandiPriceRecord(
        commodity="Chilli",
        variety="Teja (S17)",
        market="Guntur Mirchi Yard",
        district="Guntur",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=13500.0,
        modal_price_inr_per_qtl=16800.0,
        max_price_inr_per_qtl=19500.0,
        latitude=16.2990,
        longitude=80.4250,
    ),
    MandiPriceRecord(
        commodity="Chilli",
        variety="Teja",
        market="Khammam AMC",
        district="Khammam",
        state="Telangana",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=13000.0,
        modal_price_inr_per_qtl=16100.0,
        max_price_inr_per_qtl=18600.0,
        latitude=17.2473,
        longitude=80.1514,
    ),
    MandiPriceRecord(
        commodity="Chilli",
        variety="Wonder Hot",
        market="Warangal Enumamula Market",
        district="Warangal",
        state="Telangana",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=12800.0,
        modal_price_inr_per_qtl=15400.0,
        max_price_inr_per_qtl=17800.0,
        latitude=17.9689,
        longitude=79.5941,
    ),
    # --- GROUNDNUT ---
    MandiPriceRecord(
        commodity="Groundnut",
        variety="K-6 Pods",
        market="Anantapur AMC",
        district="Anantapur",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=5600.0,
        modal_price_inr_per_qtl=6450.0,
        max_price_inr_per_qtl=7100.0,
        latitude=14.6819,
        longitude=77.6006,
    ),
    MandiPriceRecord(
        commodity="Groundnut",
        variety="Pods",
        market="Kurnool Adoni AMC",
        district="Kurnool",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=5800.0,
        modal_price_inr_per_qtl=6650.0,
        max_price_inr_per_qtl=7350.0,
        latitude=15.6279,
        longitude=77.2750,
    ),
    MandiPriceRecord(
        commodity="Groundnut",
        variety="Pods",
        market="Tirupati AMC",
        district="Tirupati",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=5500.0,
        modal_price_inr_per_qtl=6300.0,
        max_price_inr_per_qtl=6950.0,
        latitude=13.6288,
        longitude=79.4192,
    ),
    # --- COTTON ---
    MandiPriceRecord(
        commodity="Cotton",
        variety="Long Staple",
        market="Guntur Cotton Market",
        district="Guntur",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=6800.0,
        modal_price_inr_per_qtl=7350.0,
        max_price_inr_per_qtl=7800.0,
        latitude=16.3067,
        longitude=80.4365,
    ),
    MandiPriceRecord(
        commodity="Cotton",
        variety="Medium Staple",
        market="Kurnool Adoni Cotton Yard",
        district="Kurnool",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=6600.0,
        modal_price_inr_per_qtl=7150.0,
        max_price_inr_per_qtl=7600.0,
        latitude=15.6279,
        longitude=77.2750,
    ),
    MandiPriceRecord(
        commodity="Cotton",
        variety="Long Staple",
        market="Warangal Enumamula Cotton Yard",
        district="Warangal",
        state="Telangana",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=6900.0,
        modal_price_inr_per_qtl=7450.0,
        max_price_inr_per_qtl=7900.0,
        latitude=17.9689,
        longitude=79.5941,
    ),
    # --- ONION ---
    MandiPriceRecord(
        commodity="Onion",
        variety="Red",
        market="Kurnool Onion Market",
        district="Kurnool",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1600.0,
        modal_price_inr_per_qtl=2250.0,
        max_price_inr_per_qtl=2800.0,
        latitude=15.8281,
        longitude=78.0373,
    ),
    MandiPriceRecord(
        commodity="Onion",
        variety="Red",
        market="Lasalgaon APMC",
        district="Nashik",
        state="Maharashtra",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1800.0,
        modal_price_inr_per_qtl=2450.0,
        max_price_inr_per_qtl=3000.0,
        latitude=20.1450,
        longitude=74.2280,
    ),
    MandiPriceRecord(
        commodity="Onion",
        variety="Red",
        market="Vijayawada Onion Market",
        district="NTR",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1900.0,
        modal_price_inr_per_qtl=2550.0,
        max_price_inr_per_qtl=3100.0,
        latitude=16.5062,
        longitude=80.6480,
    ),
    # --- BANANA ---
    MandiPriceRecord(
        commodity="Banana",
        variety="Grand Naine (G9)",
        market="Kadapa Pulivendula Banana Hub",
        district="YSR Kadapa",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1300.0,
        modal_price_inr_per_qtl=1750.0,
        max_price_inr_per_qtl=2200.0,
        latitude=14.4220,
        longitude=78.2260,
    ),
    MandiPriceRecord(
        commodity="Banana",
        variety="Grand Naine (G9)",
        market="Anantapur Tadipatri Fruit Yard",
        district="Anantapur",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1350.0,
        modal_price_inr_per_qtl=1850.0,
        max_price_inr_per_qtl=2300.0,
        latitude=14.9091,
        longitude=78.0092,
    ),
    MandiPriceRecord(
        commodity="Banana",
        variety="Grand Naine",
        market="Rajahmundry Ravulapalem Banana Market",
        district="Dr. B.R. Ambedkar Konaseema",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=1250.0,
        modal_price_inr_per_qtl=1650.0,
        max_price_inr_per_qtl=2100.0,
        latitude=16.7630,
        longitude=81.8400,
    ),
    # --- TURMERIC ---
    MandiPriceRecord(
        commodity="Turmeric",
        variety="Finger",
        market="Duggirala AMC",
        district="Guntur",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=11200.0,
        modal_price_inr_per_qtl=12800.0,
        max_price_inr_per_qtl=14500.0,
        latitude=16.3270,
        longitude=80.6250,
    ),
    MandiPriceRecord(
        commodity="Turmeric",
        variety="Bulb / Finger",
        market="Kadapa AMC",
        district="YSR Kadapa",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=10500.0,
        modal_price_inr_per_qtl=12100.0,
        max_price_inr_per_qtl=13800.0,
        latitude=14.4673,
        longitude=78.8242,
    ),
    # --- MAIZE, RED GRAM, WHEAT, SOYBEAN ---
    MandiPriceRecord(
        commodity="Maize",
        variety="Yellow",
        market="Vijayawada Grain Market",
        district="NTR",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=2100.0,
        modal_price_inr_per_qtl=2320.0,
        max_price_inr_per_qtl=2500.0,
        latitude=16.5062,
        longitude=80.6480,
    ),
    MandiPriceRecord(
        commodity="Red Gram",
        variety="Local",
        market="Ongole AMC",
        district="Prakasam",
        state="Andhra Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=7100.0,
        modal_price_inr_per_qtl=7750.0,
        max_price_inr_per_qtl=8300.0,
        latitude=15.5057,
        longitude=80.0499,
    ),
    MandiPriceRecord(
        commodity="Wheat",
        variety="Sharbati / Mill Quality",
        market="Indore Grain Mandi",
        district="Indore",
        state="Madhya Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=2350.0,
        modal_price_inr_per_qtl=2580.0,
        max_price_inr_per_qtl=2900.0,
        latitude=22.7196,
        longitude=75.8577,
    ),
    MandiPriceRecord(
        commodity="Soybean",
        variety="Yellow",
        market="Indore Mandi",
        district="Indore",
        state="Madhya Pradesh",
        arrival_date=PLACEHOLDER_MANDI_DATE,
        min_price_inr_per_qtl=4550.0,
        modal_price_inr_per_qtl=4890.0,
        max_price_inr_per_qtl=5200.0,
        latitude=22.7196,
        longitude=75.8577,
    ),
]

# Old name, kept because other modules import it.
REFERENCE_MANDI_RECORDS = ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS

# ---------------------------------------------------------------------------
# Verification (checked 2026-12-05)
# ---------------------------------------------------------------------------

#: Town of each market whose coordinates were compared with the Open-Meteo geocoder,
#: and the distance in km between the stored point and the geocoder's town centre.
GEOCODER_CHECKED_KM: dict[str, float] = {
    "Nuzvid Fruit Market": 0.1,
    "Vijayawada Nunna Mango Yard": 0.9,
    "Guntur Fruit Market": 2.3,
    "Guntur Cotton Market": 2.3,
    "Guntur Mirchi Yard": 3.4,
    "Chittoor Mango Market": 0.9,
    "Chennai Koyambedu Wholesale Market": 0.8,
    "Madanapalle Tomato Market": 0.0,
    "Vijayawada Rythu Bazaar Wholesale": 0.2,
    "Vijayawada Onion Market": 0.2,
    "Vijayawada Grain Market": 0.2,
    "Kurnool Market Yard": 0.2,
    "Kurnool Onion Market": 0.2,
    "Tenali AMC": 0.0,
    "Eluru AMC": 1.0,
    "Nellore AMC": 0.8,
    "Ludhiana Grain Market": 1.3,
    "Khammam AMC": 0.8,
    "Warangal Enumamula Market": 3.6,
    "Warangal Enumamula Cotton Yard": 3.6,
    "Anantapur AMC": 0.9,
    "Kurnool Adoni AMC": 0.0,
    "Kurnool Adoni Cotton Yard": 0.0,
    "Tirupati AMC": 0.7,
    "Lasalgaon APMC": 1.2,
    "Kadapa Pulivendula Banana Hub": 0.1,
    "Anantapur Tadipatri Fruit Yard": 0.1,
    "Rajahmundry Ravulapalem Banana Market": 0.2,
    "Duggirala AMC": 0.5,
    "Kadapa AMC": 1.4,
    "Ongole AMC": 0.6,
    "Indore Grain Mandi": 2.5,
    "Indore Mandi": 2.5,
}


def mandi_row_id(rec: MandiPriceRecord) -> str:
    return f"{rec.commodity} | {rec.market}"


def _mandi_record(rec: MandiPriceRecord) -> VerificationRecord:
    km = GEOCODER_CHECKED_KM.get(rec.market)
    if km is None:
        coords = "Coordinates not checked."
        keys: tuple[str, ...] = ()
    else:
        coords = (
            f"Coordinates are {km} km from the geocoder's centre of the town (the town, not the market yard, was checked)."
        )
        keys = ("open_meteo_geocoding",)
    return record(
        "unverified",
        "PRICE IS INVENTED: an illustrative placeholder, never checked and not checkable. "
        "Whether a market of exactly this name exists was not checked either. " + coords,
        *keys,
    )


MANDI_VERIFICATION: dict[str, VerificationRecord] = {
    mandi_row_id(r): _mandi_record(r) for r in ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS
}
