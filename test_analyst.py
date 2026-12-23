from analyst import DroneSecurityAnalyst
from data import SIMULATED_MISSION


def setup_agent():
    agent = DroneSecurityAnalyst(db_path=":memory:")
    agent.ingest_frames(SIMULATED_MISSION)
    return agent


def test_truck_logged_and_indexed_correctly():
    agent = setup_agent()
    trucks = agent.query_frames(object_filter="truck")
    assert len(trucks) == 3
    assert trucks[0]["timestamp"] == "08:30"
    assert trucks[1]["zone"] == "garage"


def test_midnight_loitering_alert_raised():
    agent = setup_agent()
    alerts = agent.get_alerts()
    loiter_alerts = [a for a in alerts if a["rule_triggered"] == "AFTER_HOURS_LOITERING"]
    assert len(loiter_alerts) >= 1
    assert loiter_alerts[0]["severity"] == "HIGH"


def test_repeat_vehicle_context_alert():
    agent = setup_agent()
    alerts = agent.get_alerts()
    repeat_alerts = [a for a in alerts if a["rule_triggered"] == "REPEAT_VEHICLE_ENTRY"]
    assert len(repeat_alerts) == 1


def test_low_battery_safety_alert():
    agent = setup_agent()
    alerts = agent.get_alerts()
    battery_alerts = [a for a in alerts if a["rule_triggered"] == "LOW_BATTERY_RTH"]
    assert len(battery_alerts) == 1


def test_follow_up_qa_answers():
    agent = setup_agent()
    ans = agent.answer_question("What objects were in the video?")
    assert "truck" in ans.lower()
    assert "person" in ans.lower()