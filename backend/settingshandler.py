import copy
import json
import os
import stat
from dotenv import dotenv_values

config = dotenv_values("watermeter/.env")

SETTINGSPATH = config["settingspath"]

# Sections whose "password" is a secret: stored in settings.json, but never
# handed back out through the REST API (see maskPasswords/mergePasswords).
PASSWORD_SECTIONS = ("mqtt", "smtp")

# settings.json holds the MQTT and SMTP passwords in plain text (the backend
# needs them in plain text to log in), so only the owner may read it.
SETTINGS_FILE_MODE = 0o600


def _restrictPermissions():
    """Tighten settings.json to owner-only, e.g. for files written before
    this existed with the default (world-readable) umask."""
    try:
        if stat.S_IMODE(os.stat(SETTINGSPATH).st_mode) != SETTINGS_FILE_MODE:
            os.chmod(SETTINGSPATH, SETTINGS_FILE_MODE)
    except OSError:
        # Not fatal: e.g. a file owned by another user. Reading still works.
        pass


def _writeFile(content: str):
    # Create the file owner-only from the start, so it is never readable by
    # others, not even for a moment.
    fd = os.open(SETTINGSPATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, SETTINGS_FILE_MODE)
    with os.fdopen(fd, 'w') as file:
        file.write(content)
    _restrictPermissions()


def readSettings():
    if os.path.exists(SETTINGSPATH) and os.path.getsize(SETTINGSPATH) > 0:
        _restrictPermissions()
        with open(SETTINGSPATH, 'r') as file:
            settings = json.load(file)
        # Backfill for settings files written before developer mode
        # existed.
        settings.setdefault("developerMode", False)
        return settings
    else:
        # Passwords start empty, so the settings page shows them as "not
        # set yet" instead of pretending a dummy password was stored.
        settings = {"mqtt":{"broker":"192.168.1.2","port":1883,"username":"a","password":""},"smtp":{"server":"smtp.strato.com","port":465,"sender":"dummy@mail.com","recipient":"dummy@mail.com","password":""},"developerMode":False}
        _writeFile(json.dumps(settings))
        return settings

def writeSettings(settings: str):
    _writeFile(settings)


def mergePasswords(newSettings: dict, storedSettings: dict) -> dict:
    """
    The settings page never gets the stored passwords, so it sends an empty
    password when the user didn't type a new one. Keep the stored password
    in that case instead of overwriting it with "".
    """
    merged = copy.deepcopy(newSettings)
    for section in PASSWORD_SECTIONS:
        if not merged.get(section, {}).get("password"):
            merged.setdefault(section, {})["password"] = storedSettings.get(section, {}).get("password", "")
    return merged


def maskPasswords(settings: dict) -> dict:
    """Settings as the REST API hands them out: each password replaced by
    whether one is stored."""
    masked = copy.deepcopy(settings)
    for section in PASSWORD_SECTIONS:
        values = masked.get(section, {})
        values["passwordSet"] = bool(values.pop("password", ""))
    return masked


if __name__ == "__main__":
    settings = readSettings()
    print(maskPasswords(settings))
