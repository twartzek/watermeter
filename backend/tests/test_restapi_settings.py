"""
Tests for the settings endpoints in restapi.py: passwords are write-only,
the API never hands them back out (it has no login), and an empty password
on save keeps the stored one.
"""
import json


def _settings(restapi, mqtt_pw="", smtp_pw=""):
    return restapi.Settings(
        mqtt=restapi.Mqtt(broker="b", port=1, username="u", password=mqtt_pw),
        smtp=restapi.Smtp(
            server="s", port=1, sender="a@b.de", recipient="a@b.de", password=smtp_pw
        ),
    )


def _on_disk(path):
    with open(path) as f:
        return json.load(f)


def test_get_settings_does_not_return_passwords(restapi_module, tmp_settings):
    restapi_module.storeSettings(_settings(restapi_module, "mqttsecret", "smtpsecret"))

    out = restapi_module.getSettings().model_dump()

    assert "mqttsecret" not in json.dumps(out)
    assert "smtpsecret" not in json.dumps(out)
    assert out["mqtt"]["passwordSet"] is True
    assert out["smtp"]["passwordSet"] is True


def test_get_settings_reports_missing_passwords(restapi_module, tmp_settings):
    out = restapi_module.getSettings()

    assert out.mqtt.passwordSet is False
    assert out.smtp.passwordSet is False


def test_store_settings_response_does_not_return_passwords(restapi_module, tmp_settings):
    out = restapi_module.storeSettings(_settings(restapi_module, "mqttsecret", "smtpsecret"))

    assert "secret" not in out.model_dump_json()
    assert out.mqtt.passwordSet is True


def test_store_settings_with_empty_password_keeps_stored_one(restapi_module, tmp_settings):
    restapi_module.storeSettings(_settings(restapi_module, "mqttsecret", "smtpsecret"))

    restapi_module.storeSettings(_settings(restapi_module, "", "newsmtp"))

    stored = _on_disk(tmp_settings)
    assert stored["mqtt"]["password"] == "mqttsecret"
    assert stored["smtp"]["password"] == "newsmtp"
