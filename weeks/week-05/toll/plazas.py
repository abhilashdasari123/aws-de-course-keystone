"""Official plazas for the toll lab — Telangana and Andhra Pradesh."""
# (id, city name, state, car, bus, truck) in INR
PLAZAS = [
    ("P01", "Hyderabad", "Telangana", 80, 150, 200),
    ("P02", "Warangal", "Telangana", 90, 160, 210),
    ("P03", "Nizamabad", "Telangana", 70, 140, 180),
    ("P04", "Karimnagar", "Telangana", 85, 155, 205),
    ("P05", "Khammam", "Telangana", 75, 145, 190),
    ("P06", "Mahbubnagar", "Telangana", 72, 142, 185),
    ("P07", "Nalgonda", "Telangana", 78, 148, 195),
    ("P08", "Siddipet", "Telangana", 82, 152, 202),
    ("P09", "Visakhapatnam", "Andhra Pradesh", 88, 158, 208),
    ("P10", "Vijayawada", "Andhra Pradesh", 92, 162, 215),
    ("P11", "Guntur", "Andhra Pradesh", 76, 146, 188),
    ("P12", "Nellore", "Andhra Pradesh", 74, 144, 186),
    ("P13", "Tirupati", "Andhra Pradesh", 86, 156, 203),
    ("P14", "Kakinada", "Andhra Pradesh", 79, 149, 196),
    ("P15", "Rajahmundry", "Andhra Pradesh", 81, 151, 201),
]

TARIFF_ROW_COUNT = len(PLAZAS) * 3