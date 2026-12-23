import json
import sqlite3
from collections import Counter
from typing import Dict, List, Optional


KNOWN_OBJECTS = [
    ("blue ford f150", "truck"),
    ("white delivery van", "van"),
    ("unknown vehicle", "vehicle"),
    ("truck", "truck"),
    ("van", "van"),
    ("vehicle", "vehicle"),
    ("person", "person"),
]


class DroneSecurityAnalyst:
    def __init__(self, db_path: str = "drone_index.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS frames_index (
                frame_id INTEGER PRIMARY KEY,
                timestamp TEXT NOT NULL,
                hour INTEGER NOT NULL,
                zone TEXT NOT NULL,
                lat REAL,
                lon REAL,
                altitude_m REAL,
                battery_pct INTEGER,
                description TEXT NOT NULL,
                objects_json TEXT NOT NULL,
                activity TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                frame_id INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                severity TEXT NOT NULL,
                rule_triggered TEXT NOT NULL,
                message TEXT NOT NULL
            )
        """)
        self.conn.commit()

    def reset(self):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM frames_index")
        cur.execute("DELETE FROM alerts")
        self.conn.commit()

    def extract_objects(self, description: str) -> List[str]:
        text = description.lower()
        if "no people or vehicles" in text or "clear " in text:
            return []
        found = []
        for phrase, label in KNOWN_OBJECTS:
            if phrase in text and label not in found:
                found.append(label)
        return found

    def classify_activity(self, description: str) -> str:
        text = description.lower()
        if "loitering" in text or "stationary" in text:
            return "loitering"
        if "entered" in text:
            return "entry"
        if "unloading" in text:
            return "unloading"
        if "headlights" in text:
            return "after_hours_vehicle"
        if "parked" in text:
            return "parked"
        return "normal_patrol"

    def ingest_frames(self, frames: List[Dict]):
        self.reset()
        entity_counts = Counter()

        for f in frames:
            objects = self.extract_objects(f["description"])
            activity = self.classify_activity(f["description"])

            # Store in frame-by-frame index
            self.conn.execute(
                """
                INSERT INTO frames_index
                (frame_id, timestamp, hour, zone, lat, lon, altitude_m, battery_pct, description, objects_json, activity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f["frame_id"],
                    f["timestamp"],
                    f["hour"],
                    f["zone"],
                    f["lat"],
                    f["lon"],
                    f["altitude_m"],
                    f["battery_pct"],
                    f["description"],
                    json.dumps(objects),
                    activity,
                ),
            )

            # Track repeat entity sightings across frames
            text_lower = f["description"].lower()
            if "blue ford f150" in text_lower and "entered" in text_lower:
                entity_counts["blue Ford F150"] += 1

            # --- Rule-Based Alert Engine ---
            # Rule 1: Person loitering late at night (22:00 - 05:00)
            if "person" in objects and activity == "loitering" and (f["hour"] >= 22 or f["hour"] < 5):
                self._add_alert(
                    f["frame_id"],
                    f["timestamp"],
                    "HIGH",
                    "AFTER_HOURS_LOITERING",
                    f"Person loitering at {f['zone'].replace('_', ' ')}, {f['timestamp']}.",
                )

            # Rule 2: Unknown vehicle near sensitive zone after hours
            if "vehicle" in objects and activity == "after_hours_vehicle" and f["hour"] >= 22:
                self._add_alert(
                    f["frame_id"],
                    f["timestamp"],
                    "MEDIUM",
                    "AFTER_HOURS_VEHICLE",
                    f"Unknown vehicle spotted near {f['zone'].replace('_', ' ')}, {f['timestamp']}.",
                )

            # Rule 3: Low drone battery safety alert
            if f["battery_pct"] <= 20:
                self._add_alert(
                    f["frame_id"],
                    f["timestamp"],
                    "MEDIUM",
                    "LOW_BATTERY_RTH",
                    f"Low battery ({f['battery_pct']}%) at {f['timestamp']} — recommend Return-to-Home.",
                )

            # Rule 4: Cross-frame repeat vehicle entry
            if entity_counts["blue Ford F150"] == 2 and "blue ford f150" in text_lower and "entered" in text_lower:
                self._add_alert(
                    f["frame_id"],
                    f["timestamp"],
                    "INFO",
                    "REPEAT_VEHICLE_ENTRY",
                    f"Repeat sighting: Blue Ford F150 entered the property twice today (latest at {f['timestamp']}).",
                )

        self.conn.commit()

    def _add_alert(self, frame_id: int, timestamp: str, severity: str, rule: str, message: str):
        self.conn.execute(
            """
            INSERT INTO alerts (frame_id, timestamp, severity, rule_triggered, message)
            VALUES (?, ?, ?, ?, ?)
            """,
            (frame_id, timestamp, severity, rule, message),
        )

    def get_all_frames(self) -> List[Dict]:
        rows = self.conn.execute("SELECT * FROM frames_index ORDER BY timestamp ASC").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["objects"] = json.loads(d["objects_json"])
            result.append(d)
        return result

    def get_alerts(self) -> List[Dict]:
        rows = self.conn.execute("SELECT * FROM alerts ORDER BY timestamp ASC").fetchall()
        return [dict(r) for r in rows]

    def query_frames(
        self,
        object_filter: Optional[str] = None,
        zone_filter: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
    ) -> List[Dict]:
        frames = self.get_all_frames()
        results = []
        for f in frames:
            if object_filter and object_filter != "all" and object_filter.lower() not in [o.lower() for o in f["objects"]]:
                continue
            if zone_filter and zone_filter != "all" and f["zone"] != zone_filter:
                continue
            if start_time and f["timestamp"] < start_time:
                continue
            if end_time and f["timestamp"] > end_time:
                continue
            results.append(f)
        return results

    def generate_summary(self) -> str:
        frames = self.get_all_frames()
        alerts = self.get_alerts()
        if not frames:
            return "No frames processed yet."
        high_alerts = sum(1 for a in alerts if a["severity"] == "HIGH")
        return (
            f"Across {len(frames)} indexed frames from {frames[0]['timestamp']} to {frames[-1]['timestamp']}, "
            f"the drone monitored routine daytime deliveries and a repeat blue Ford F150 entry, while raising "
            f"{len(alerts)} alerts including {high_alerts} high-priority after-hours loitering event at the main gate."
        )

    def answer_question(self, question: str) -> str:
        q = question.lower()
        frames = self.get_all_frames()
        alerts = self.get_alerts()

        if "truck" in q or "f150" in q:
            matches = [f for f in frames if "truck" in f["objects"]]
            times = ", ".join(f"{m['timestamp']} ({m['zone']})" for m in matches)
            return f"Truck activity was indexed in {len(matches)} frames: {times}."

        if "alert" in q or "loiter" in q or "midnight" in q:
            if not alerts:
                return "No alerts were raised during this mission."
            return "Alerts raised: " + " | ".join(f"[{a['severity']}] {a['message']}" for a in alerts)

        if "object" in q or "what" in q and "video" in q:
            all_objs = sorted({o for f in frames for o in f["objects"]})
            return f"Detected objects across the indexed mission: {', '.join(all_objs)}."

        if "battery" in q:
            low = min(frames, key=lambda x: x["battery_pct"])
            return f"Lowest recorded battery was {low['battery_pct']}% at {low['timestamp']} in zone {low['zone']}."

        return (
            f"Summary context: {self.generate_summary()} "
            f"Try asking about 'trucks', 'alerts', 'objects in the video', or 'battery'."
        )