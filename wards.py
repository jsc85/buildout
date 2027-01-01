"""Ward lookup from the user's ward map (KML numbered 1-6, relabeled to the city's letters)."""
import re, xml.etree.ElementTree as ET
from matplotlib.path import Path
_ns = "{http://www.opengis.net/kml/2.2}"
_LET = {"1": "E", "2": "A", "3": "B", "4": "C", "5": "D", "6": "F"}
WARDS = []
for pm in ET.parse("core/data/ward_map.kml").getroot().iter(_ns + "Placemark"):
    n = re.sub(r"\D", "", pm.find(_ns + "name").text)
    pts = [tuple(map(float, c.split(",")[:2])) for c in pm.find(".//" + _ns + "coordinates").text.split()]
    WARDS.append((_LET[n], pts, Path(pts)))
WARDS.sort(key=lambda w: w[0])
def ward_letter(lon, lat):
    for w, _, p in WARDS:
        if p.contains_point((lon, lat)):
            return w
    return min(((lon - x) ** 2 * 0.58 + (lat - y) ** 2, w) for w, pts, _ in WARDS for x, y in pts)[1]
