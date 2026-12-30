# Checks GitHub Releases for a newer Skyglass and installs it.
# Only the installed app (Skyglass-win-Setup.exe, or the Linux AppImage) can update itself:
# from source or a plain build every function just says "no update".
from paths import FROZEN
from version import VERSION

REPO_URL = "https://github.com/amartyakundu/skyblock-stats"
# plain file links on the newest release (releases.win.json, releases.linux.json, the update files),
# not GitHub's API: the API allows 60 calls an hour per internet connection, these links have no such cap
UPDATE_URL = REPO_URL + "/releases/latest/download"


def get_manager():
    if not FROZEN:
        return None
    try:
        import velopack
        return velopack.UpdateManager(velopack.HttpSource(UPDATE_URL))
    except Exception:
        return None     # not installed by Setup.exe


def can_update():
    return get_manager() is not None


def check_for_update():
    # newer version as a dict, or None (up to date or can't update); raises if GitHub can't be reached
    manager = get_manager()
    if manager is None:
        return None
    info = manager.check_for_updates()
    if info is None:
        return None
    release = info.TargetFullRelease
    return {"version": release.Version, "notes": release.NotesMarkdown, "manager": manager, "info": info}


def download_update(update, progress=None):
    # progress(percent) is called from this same thread while it downloads; raises if it fails
    update["manager"].download_updates(update["info"], progress)


def install_and_restart(update):
    # closes the app, swaps in the new version, opens it again
    update["manager"].apply_updates_and_restart(update["info"])
