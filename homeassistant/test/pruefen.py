"""Richtet eine Wegwerf-Kopie mit einrichten.sh ein und prüft die Automatiken mit simulierten Geräten.

Aufruf:  python3 test/pruefen.py /pfad/zu/hass
"""
import json, os, pathlib, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

URL = "http://127.0.0.1:8123"
SOURCE = pathlib.Path(__file__).resolve().parent.parent
token = None


def call_api(path, data=None, form=False):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
        data = (urllib.parse.urlencode(data) if form else json.dumps(data)).encode()
    with urllib.request.urlopen(urllib.request.Request(URL + path, data, headers), timeout=20) as a:
        return json.loads(a.read() or "null")


def service(name, entity=None, **data):
    if entity:
        data["entity_id"] = entity
    call_api("/api/services/" + name.replace(".", "/"), data)


def state_of(entity):
    return call_api("/api/states/" + entity)


def expect(text, condition, seconds=8):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if condition():
            print("ok     ", text)
            return
        time.sleep(0.2)
    print("FEHLER ", text)
    failures.append(text)


def is_state(entity, value):
    return lambda: state_of(entity)["state"] == value


def targets_are(value):
    return lambda: all(state_of(f"climate.heizung_{i}")["attributes"]["temperature"] == value for i in range(1, 6))


def run_checks():
    missing = [z["entity_id"] for z in call_api("/api/states") if z["state"] == "unavailable"]
    expect(f"alle Geräte verfügbar {missing}", lambda: not missing, 1)

    service("cover.open_cover", "cover.alle_rollos")
    expect("alle sieben Rollos fahren auf", lambda: all(
        state_of(f"cover.{r}")["state"] == "open"
        for r in ["rollo_1", "rollo_2", "rollo_3", "rollo_4", "rollo_5", "somfy_rollo_1", "somfy_rollo_2"]))

    service("cover.stop_cover", "cover.rollo_1")

    service("input_number.set_value", "input_number.markise_windgrenze", value=30)
    service("input_number.set_value", "input_number.sim_wind", value=10)
    expect("Markise nach ruhiger Zeit freigegeben", is_state("binary_sensor.markise_gesperrt", "off"), 15)
    service("cover.open_cover", "cover.markise")
    time.sleep(1)
    expect("Markise fährt aus und bleibt draußen", is_state("cover.markise", "open"))
    service("input_number.set_value", "input_number.sim_wind", value=45)
    expect("Sperre bei 45 km/h Wind", is_state("binary_sensor.markise_gesperrt", "on"))
    expect("Markise fährt bei Wind ein", is_state("cover.markise", "closed"))
    service("cover.open_cover", "cover.markise")
    expect("Markise fährt trotz Handbefehl wieder ein", is_state("cover.markise", "closed"))
    service("input_number.set_value", "input_number.sim_wind", value=5)
    time.sleep(1)
    expect("Sperre bleibt nach dem Wind noch aktiv", is_state("binary_sensor.markise_gesperrt", "on"), 2)

    def report_wind(value, unit):
        call_api("/api/states/sensor.wind", {"state": str(value), "attributes": {"unit_of_measurement": unit}})

    report_wind(1, "km/h")
    expect("Markise wieder freigegeben", is_state("binary_sensor.markise_gesperrt", "off"), 15)
    report_wind(10, "m/s")
    expect("Sperre bei 10 m/s (36 km/h)", is_state("binary_sensor.markise_gesperrt", "on"))
    report_wind(1, "m/s")
    expect("Freigabe bei 1 m/s", is_state("binary_sensor.markise_gesperrt", "off"), 15)
    report_wind(1, "Bft")
    expect("Sperre bei unbekannter Einheit", is_state("binary_sensor.markise_gesperrt", "on"))
    report_wind(1, "km/h")

    service("input_number.set_value", "input_number.heizung_komfort", value=21)
    service("input_number.set_value", "input_number.heizung_absenkung", value=17.5)
    service("input_boolean.turn_on", "input_boolean.heizung_automatik")
    target = 21 if state_of("schedule.heizzeiten")["state"] == "on" else 17.5
    expect(f"Heizung folgt dem Zeitplan ({target} °C)", targets_are(target))
    service("light.turn_on", "light.licht_1")
    service("switch.turn_on", "switch.bewaesserung")
    service("script.haus_verlassen")
    expect("Haus verlassen: Heizung abgesenkt", targets_are(17.5))
    expect("Haus verlassen: Licht aus", is_state("light.licht_1", "off"))
    expect("Haus verlassen: Wasser aus", is_state("switch.bewaesserung", "off"))
    service("script.wieder_da")
    expect("Wieder da: Heizung folgt dem Zeitplan", targets_are(target))

    service("input_boolean.turn_on", "input_boolean.sim_regen")
    expect("Regen erkannt", is_state("binary_sensor.regen", "on"))
    service("script.turn_on", "script.garten_bewaessern")
    time.sleep(1)
    expect("Keine Bewässerung bei Regen", is_state("switch.bewaesserung", "off"), 1)
    service("input_boolean.turn_off", "input_boolean.sim_regen")
    expect("Regen vorbei", is_state("binary_sensor.regen", "off"))
    service("script.turn_on", "script.garten_bewaessern", variables={"minuten": 5})
    expect("Bewässerung startet", is_state("switch.bewaesserung", "on"))
    expect("Sicherung schaltet Wasser ab", is_state("switch.bewaesserung", "off"))

    before = state_of("automation.waschmaschine_ist_fertig")["attributes"]["last_triggered"]
    service("input_select.select_option", "input_select.sim_waschmaschine", option="in_use")
    service("input_select.select_option", "input_select.sim_waschmaschine", option="program_ended")
    expect("Meldung, wenn die Wäsche fertig ist", lambda: state_of(
        "automation.waschmaschine_ist_fertig")["attributes"]["last_triggered"] != before)

    away, vacuum = "input_boolean.abwesend", "vacuum.staubsauger"
    service("input_boolean.turn_off", "input_boolean.staubsauger_bei_abwesenheit")
    service("input_boolean.turn_on", away)
    time.sleep(1)
    expect("Staubsauger bleibt ohne Freigabe stehen", is_state(vacuum, "docked"), 1)
    service("input_boolean.turn_off", away)
    service("input_boolean.turn_on", "input_boolean.staubsauger_bei_abwesenheit")
    service("input_boolean.turn_on", away)
    expect("Staubsauger startet, wenn alle weg sind", is_state(vacuum, "cleaning"))
    service("vacuum.pause", vacuum)
    expect("Staubsauger pausiert", is_state(vacuum, "paused"))
    service("vacuum.return_to_base", vacuum)
    expect("Staubsauger fährt zur Station", is_state(vacuum, "docked"))
    service("input_boolean.turn_off", away)
    service("input_boolean.turn_on", away)
    time.sleep(1)
    expect("Staubsauger startet nur einmal am Tag", is_state(vacuum, "docked"), 1)
    service("input_boolean.turn_off", away)

    def sun(azimuth, elevation):
        call_api("/api/states/sensor.test_sonne", {"state": "above_horizon", "attributes": {"azimuth": azimuth, "elevation": elevation}})

    def light(lux):
        call_api("/api/states/sensor.helligkeit", {"state": str(lux), "attributes": {"unit_of_measurement": "lx"}})

    def position_is(cover, value):
        return lambda: state_of(cover)["attributes"]["current_position"] == value

    kitchen, living, other = "cover.rollo_1", "cover.rollo_2", "cover.rollo_3"
    east, west = "binary_sensor.sonne_auf_ostseite", "binary_sensor.sonne_auf_westseite"
    sun(180, 60)
    service("input_number.set_value", "input_number.sonnenschutz_position", value=30)
    service("cover.open_cover", "cover.alle_rollos")
    sun(90, 20)
    expect("Morgens Sonne auf der Ostseite, auch ohne Helligkeitssensor", is_state(east, "on"))
    time.sleep(1)
    expect("Ohne Freigabe bleibt das Rollo offen", position_is(kitchen, 100), 1)
    service("input_boolean.turn_on", "input_boolean.sonnenschutz")
    expect("Küche wird morgens beschattet", position_is(kitchen, 30))
    expect("Wohnzimmer bleibt morgens offen", position_is(living, 100), 1)
    sun(180, 60)
    expect("Küche öffnet wieder, wenn die Sonne weg ist", position_is(kitchen, 100))
    light(5000)
    sun(270, 20)
    time.sleep(3)
    expect("Bei trübem Himmel keine Beschattung", position_is(living, 100), 1)
    light(30000)
    expect("Wohnzimmer wird abends beschattet", position_is(living, 30))
    expect("Küche bleibt abends offen", position_is(kitchen, 100), 1)
    service("cover.set_cover_position", living, position=60)
    sun(180, 60)
    expect("Sonne weg von der Westseite", is_state(west, "off"))
    time.sleep(1)
    expect("Von Hand verstelltes Rollo bleibt stehen", position_is(living, 60), 1)
    service("cover.close_cover", "cover.alle_rollos")
    light(30000)
    sun(90, 20)
    expect("Sonne wieder auf der Ostseite", is_state(east, "on"))
    time.sleep(1)
    expect("Geschlossenes Rollo bleibt zu", position_is(kitchen, 0), 1)
    service("automation.trigger", "automation.rollos_morgens_offnen")
    expect("Morgens öffnen: Küche gleich in Schattenstellung", position_is(kitchen, 30))
    expect("Morgens öffnen: übrige Rollos ganz offen", position_is(other, 100))

    def door(state):
        call_api("/api/states/binary_sensor.terrassentuer", {"state": state})

    door_cover = "cover.rollo_5"
    service("cover.open_cover", "cover.alle_rollos")
    sun(180, 60)
    expect("Westseite ohne Sonne", is_state(west, "off"))
    sun(270, 20)
    expect("Wohnzimmerfenster beschattet", position_is(other, 30))
    expect("Türrollo bleibt ohne Türsensor oben", position_is(door_cover, 100), 1)
    service("automation.trigger", "automation.rollos_abends_schliessen")
    expect("Abends schließen: Fenster zu", position_is(other, 0))
    expect("Abends schließen: Türrollo bleibt ohne Türsensor oben", position_is(door_cover, 100), 1)
    door("on")
    service("automation.trigger", "automation.rollos_abends_schliessen")
    service("script.gute_nacht")
    time.sleep(1)
    expect("Offene Tür: Türrollo bleibt oben, auch bei Gute Nacht", position_is(door_cover, 100), 1)
    door("off")
    service("cover.open_cover", "cover.alle_rollos")
    sun(180, 60)
    expect("Westseite wieder ohne Sonne", is_state(west, "off"))
    sun(270, 20)
    expect("Geschlossene Tür: Türrollo wird beschattet", position_is(door_cover, 30))
    service("automation.trigger", "automation.rollos_abends_schliessen")
    expect("Geschlossene Tür: Türrollo schließt abends", position_is(door_cover, 0))

    service("script.gute_nacht")
    expect("Gute Nacht: alle Rollos zu", is_state("cover.alle_rollos", "closed"))


def install(cfg):
    """Wie auf dem Pi: Auslieferungszustand von Home Assistant, dann das Skript mit nachgebautem 'ha'."""
    (cfg / "themes").mkdir(parents=True)
    (cfg / "configuration.yaml").write_text(
        "default_config:\nfrontend:\n  themes: !include_dir_merge_named themes\n"
        "automation: !include automations.yaml\nscript: !include scripts.yaml\nscene: !include scenes.yaml\n")
    (cfg / "automations.yaml").write_text("[]\n")
    (cfg / "scripts.yaml").write_text("")
    (cfg / "scenes.yaml").write_text("")
    tools = cfg.parent / "bin"
    tools.mkdir()
    fake = tools / "ha"
    fake.write_text('#!/bin/sh\nexit "${FAKE_HA_CHECK:-0}"\n')
    fake.chmod(0o755)
    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}",
           "JARVIS_CONFIG_DIR": str(cfg), "JARVIS_QUELLE": str(SOURCE)}

    def script(**extra):
        return subprocess.run(["bash", str(SOURCE / "einrichten.sh")], env={**env, **extra}, capture_output=True, text=True)

    before = (cfg / "configuration.yaml").read_text()
    result = script(FAKE_HA_CHECK="1")
    expect("Fehlgeschlagene Prüfung stellt alles wieder her", lambda: result.returncode == 1
           and (cfg / "configuration.yaml").read_text() == before and not list((cfg / "packages").iterdir()), 1)
    first = script()
    expect(f"Einrichtung läuft durch {first.stderr}", lambda: first.returncode == 0, 1)

    own = cfg / "packages/jarvis_eigene/heizzeiten.yaml"
    gone = cfg / "packages/jarvis_simulation/sim_rollo_5.yaml"
    own_text, gone_text = own.read_text(), gone.read_text()
    own.write_text(own_text + "# eigen\n")
    gone.unlink()
    (cfg / "packages/jarvis/rollos.yaml").write_text("veraltet")
    second = script()
    expect("Aktualisierung behält eigene Heizzeiten und gelöschte Simulationen", lambda: second.returncode == 0
           and own.read_text().endswith("# eigen\n") and not gone.exists()
           and "veraltet" not in (cfg / "packages/jarvis/rollos.yaml").read_text()
           and (cfg / "configuration.yaml").read_text().count("packages:") == 1, 1)
    gone.write_text(gone_text)


failures = []
with tempfile.TemporaryDirectory() as folder:
    cfg = pathlib.Path(folder) / "cfg"
    install(cfg)
    # Lange Wartezeiten nur in der Testkopie verkürzen
    for name, long, short in [("markise", "00:15:00", "00:00:03"), ("garten", "00:30:00", "00:00:04")]:
        path = cfg / "packages" / "jarvis" / f"{name}.yaml"
        text = path.read_text()
        assert text.count(long) == 1, f"{long} in {path.name} nicht eindeutig"
        path.write_text(text.replace(long, short))
    path = cfg / "packages/jarvis/sonnenschutz.yaml"
    path.write_text(path.read_text().replace("00:05:00", "00:00:01").replace("00:20:00", "00:00:01")
                    .replace("'sun.sun'", "'sensor.test_sonne'")
                    .replace("[5, 6, 7, 8, 9]", str(list(range(1, 13)))))
    log = open(pathlib.Path(folder) / "hass.txt", "w+")
    hass = subprocess.Popen([sys.argv[1], "-c", str(cfg)], stdout=log, stderr=log)
    try:
        for _ in range(240):
            try:
                call_api("/api/onboarding")
                break
            except (urllib.error.URLError, OSError):
                time.sleep(0.5)
        # Wegwerf-Benutzer in der Wegwerf-Kopie
        code = call_api("/api/onboarding/users", dict(client_id=URL + "/", name="Test", username="test", password="test", language="de"))["auth_code"]
        token = call_api("/auth/token", dict(client_id=URL + "/", grant_type="authorization_code", code=code), form=True)["access_token"]
        for step in ("core_config", "analytics"):
            call_api(f"/api/onboarding/{step}", {})
        call_api("/api/onboarding/integration", dict(client_id=URL + "/", redirect_uri=URL + "/"))
        for _ in range(120):
            if call_api("/api/config")["state"] == "RUNNING":
                break
            time.sleep(0.5)
        if "--liste" in sys.argv:
            print(*sorted(z["entity_id"] + " = " + z["state"] for z in call_api("/api/states")), sep="\n")
        run_checks()
        if "--offen" in sys.argv:
            print("TOKEN", token, flush=True)
            time.sleep(600)
    finally:
        hass.terminate()
        hass.wait(30)
        log.seek(0)
        for line in log:
            if "ERROR" in line or ("WARNING" in line and ("template" in line or "automation" in line)):
                print("LOG", line.strip()[:300])
print(f"{len(failures)} Fehler")
sys.exit(bool(failures))
