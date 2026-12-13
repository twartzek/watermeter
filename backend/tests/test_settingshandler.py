"""
Tests for the developerMode default/backfill added to settingshandler.py.
"""
import json
import os


def _settings_path():
    import settingshandler
    return settingshandler.SETTINGSPATH


def test_read_settings_creates_defaults_with_developer_mode_off(tmp_settings):
    import settingshandler

    settings = settingshandler.readSettings()

    assert settings["developerMode"] is False
    # File written to disk should also carry the default, not just the
    # in-memory return value.
    with open(_settings_path()) as f:
        on_disk = json.load(f)
    assert on_disk["developerMode"] is False


def test_read_settings_backfills_missing_developer_mode(tmp_settings):
    import settingshandler

    # Simulate a settings.json written before developerMode existed.
    legacy = {
        "mqtt": {"broker": "b", "port": 1, "username": "u", "password": "p"},
        "smtp": {
            "server": "s",
            "port": 1,
            "sender": "a@b.de",
            "recipient": "a@b.de",
            "password": "p",
        },
    }
    with open(_settings_path(), "w") as f:
        json.dump(legacy, f)

    settings = settingshandler.readSettings()

    assert settings["developerMode"] is False
    assert settings["mqtt"]["broker"] == "b"


def test_read_settings_preserves_developer_mode_true(tmp_settings):
    import settingshandler

    existing = {
        "mqtt": {"broker": "b", "port": 1, "username": "u", "password": "p"},
        "smtp": {
            "server": "s",
            "port": 1,
            "sender": "a@b.de",
            "recipient": "a@b.de",
            "password": "p",
        },
        "developerMode": True,
    }
    with open(_settings_path(), "w") as f:
        json.dump(existing, f)

    settings = settingshandler.readSettings()

    assert settings["developerMode"] is True


# --- Password handling: owner-only file, write-only passwords in the API ---

def _stored_settings(mqtt_pw="mqttsecret", smtp_pw="smtpsecret"):
    return {
        "mqtt": {"broker": "b", "port": 1, "username": "u", "password": mqtt_pw},
        "smtp": {
            "server": "s",
            "port": 1,
            "sender": "a@b.de",
            "recipient": "a@b.de",
            "password": smtp_pw,
        },
        "developerMode": False,
    }


def _mode(path):
    import stat
    return stat.S_IMODE(os.stat(path).st_mode)


def test_default_settings_file_is_owner_only_and_has_no_passwords(tmp_settings):
    import settingshandler

    settings = settingshandler.readSettings()

    assert _mode(_settings_path()) == 0o600
    assert settings["mqtt"]["password"] == ""
    assert settings["smtp"]["password"] == ""


def test_write_settings_creates_owner_only_file(tmp_settings):
    import settingshandler

    settingshandler.writeSettings(json.dumps(_stored_settings()))

    assert _mode(_settings_path()) == 0o600


def test_read_settings_tightens_existing_world_readable_file(tmp_settings):
    import settingshandler

    with open(_settings_path(), "w") as f:
        json.dump(_stored_settings(), f)
    os.chmod(_settings_path(), 0o644)

    settingshandler.readSettings()

    assert _mode(_settings_path()) == 0o600


def test_merge_passwords_keeps_stored_password_when_empty():
    import settingshandler

    new = _stored_settings(mqtt_pw="", smtp_pw="")
    merged = settingshandler.mergePasswords(new, _stored_settings())

    assert merged["mqtt"]["password"] == "mqttsecret"
    assert merged["smtp"]["password"] == "smtpsecret"
    # Input must not be modified.
    assert new["mqtt"]["password"] == ""


def test_merge_passwords_takes_new_password_when_given():
    import settingshandler

    new = _stored_settings(mqtt_pw="newmqtt", smtp_pw="")
    merged = settingshandler.mergePasswords(new, _stored_settings())

    assert merged["mqtt"]["password"] == "newmqtt"
    assert merged["smtp"]["password"] == "smtpsecret"


def test_mask_passwords_removes_passwords():
    import settingshandler

    masked = settingshandler.maskPasswords(_stored_settings(mqtt_pw="x", smtp_pw=""))

    assert "password" not in masked["mqtt"]
    assert "password" not in masked["smtp"]
    assert masked["mqtt"]["passwordSet"] is True
    assert masked["smtp"]["passwordSet"] is False
